import os
import re
from threading import Event, RLock
from time import monotonic
from uuid import uuid4

import pexpect

from .source_cache import CellSourceCache


DIAGNOSTIC = re.compile(r"^\s*((?:Runtime|User|Internal|System) error)\b(.*)$")


class SessionLost(Exception):
    """The interpreter can no longer accept commands in its current state."""


def terminated_code(code):
    end = len(code.rstrip())
    if end and code[end - 1] != ";":
        return code[:end] + ";" + code[end:]
    return code


class MagmaSession:
    def __init__(self):
        self.child = None
        self.sources = None
        self.interrupt = Event()
        self.stopping = Event()
        self.lock = RLock()
        self.prompt = f"__JUPYTER_MAGMA_{uuid4().hex}__"
        self.start()

    def start(self):
        self.child = pexpect.spawn(
            os.environ.get("MAGMA_EXECUTABLE", "magma"),
            ["-b"], echo=False, encoding="utf-8", codec_errors="replace",
        )
        try:
            self.child.expect_exact("> ", timeout=15)
            for command in ("SetLineEditor(false);", "SetAutoColumns(false);", "SetColumns(0);"):
                self.child.sendline(command)
                self.child.expect_exact("> ", timeout=5)
            self.child.sendline(f'SetPrompt("{self.prompt}");')
            self.child.expect_exact(self.prompt, timeout=5)
            self.version = self.query(
                'Sprintf("%o.%o-%o", a, b, c) where a, b, c := GetVersion();'
            ).strip()
            # The PTY has echo disabled and commands are synchronized by the prompt.
            self.child.delaybeforesend = None
            self.sources = CellSourceCache()
        except BaseException:
            self.close()
            raise

    def close(self):
        with self.lock:
            try:
                if self.child is not None:
                    self.child.close(force=True)
            finally:
                self.child = None
                if self.sources is not None:
                    self.sources.close()
                    self.sources = None

    def query(self, command):
        with self.lock:
            self.child.sendline(command)
            try:
                self.child.expect_exact(self.prompt, timeout=5)
            except (pexpect.TIMEOUT, pexpect.EOF) as exc:
                self.close()
                raise SessionLost("Magma stopped responding. Session state was lost.") from exc
            return self.child.before.replace("\r\n", "\n")

    def execute(self, code, publish, cell_id=None):
        with self.lock:
            if self.stopping.is_set():
                raise SessionLost("The kernel is shutting down.")
            if self.child is None:
                self.start()
            source = (terminated_code(code) + "\n").encode("utf-8")
            with self.sources.source(source, cell_id) as filename:
                magma_path = str(filename).replace("\\", "\\\\").replace('"', '\\"')
                self.child.sendline(f'load "{magma_path}";')
                return self.read_cell(str(filename), publish)

    def read_cell(self, filename, publish):
        pending = ""
        first_line = True
        continued_line = False
        error = None
        deadline = None
        while True:
            if self.stopping.is_set():
                raise SessionLost("The kernel is shutting down.")
            if self.interrupt.is_set() and deadline is None:
                self.child.sendintr()
                deadline = monotonic() + 5
            if deadline is not None and monotonic() >= deadline:
                self.close()
                raise SessionLost("Magma did not recover from interruption. Session state was lost.")

            eof = False
            try:
                pending += self.child.read_nonblocking(size=65536, timeout=0.1)
            except pexpect.TIMEOUT:
                continue
            except pexpect.EOF:
                eof = True

            prompt_at = pending.find(self.prompt)
            if prompt_at >= 0:
                end = prompt_at
            elif eof:
                end = len(pending)
            else:
                end = pending.rfind("\n") + 1
                # Bound the buffer even when Magma prints a very long line.
                if len(pending) - end > 65536:
                    end = len(pending) - len(self.prompt)
            visible = []
            for line in pending[:end].splitlines(keepends=True):
                if first_line:
                    first_line = False
                    if line.startswith(f'Loading "{filename}"'):
                        continue
                line = line.replace("\r\n", "\n").replace(f'In file "{filename}"', "In this cell")
                diagnostic = None if continued_line else DIAGNOSTIC.match(line)
                continued_line = not line.endswith("\n")
                if diagnostic:
                    error = ("MagmaError", line.strip())
                else:
                    visible.append(line)
            if visible:
                publish("".join(visible))
            pending = pending[end:]
            if prompt_at >= 0:
                if deadline is not None:
                    return "KeyboardInterrupt", "Magma execution interrupted."
                return error
            if eof:
                self.close()
                raise SessionLost("Magma exited. Session state was lost; the next cell starts a new session.")
