import asyncio
import re
from html import escape
from importlib.metadata import version
from urllib.parse import urlencode

import pexpect
from ipykernel.kernelbase import Kernel

from .session import MagmaSession, SessionLost


HANDBOOK = "https://magma.maths.usyd.edu.au/magma/handbook/"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def help_data(term):
    query = urlencode({"chapters": 1, "examples": 1, "intrinsics": 1, "query": term})
    url = f"{HANDBOOK}search?{query}"
    return {
        "text/plain": f"Magma help for {term}: {url}",
        "text/html": f'<a href="{escape(url, quote=True)}">Magma help for {escape(term)}</a>',
    }


class MagmaKernel(Kernel):
    implementation = "magmakernel"
    implementation_version = version("magmakernel")
    language_info = {"name": "magma", "mimetype": "text/x-magma", "codemirror_mode": "magma", "file_extension": ".m"}
    help_links = [{"text": "Magma Handbook", "url": HANDBOOK}]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.magma = MagmaSession()
        self.language_info = {**self.language_info, "version": self.magma.version}
        self.banner = f"Magma {self.magma.version}"

    @property
    def _supports_kernel_subshells(self):
        return False

    @property
    def kernel_info(self):
        return {**super().kernel_info, "supported_features": []}

    def _send_interrupt_children(self):
        # The worker owns the PTY. The control thread only sets the flag.
        self.magma.interrupt.set()

    async def do_shutdown(self, restart):
        self.magma.stopping.set()
        await asyncio.to_thread(self.magma.close)
        return await super().do_shutdown(restart)

    async def do_execute(
        self, code, silent, store_history=True, user_expressions=None,
        allow_stdin=False, *, cell_meta=None, cell_id=None,
    ):
        reply = {"status": "ok", "execution_count": self.execution_count, "user_expressions": {}}
        code = code.strip()
        if not code:
            return reply
        if code.startswith("?"):
            if not silent:
                self.send_response(self.iopub_socket, "display_data", {
                    "data": help_data(code[1:].strip()),
                    "metadata": {},
                })
            return reply

        self.magma.interrupt.clear()
        loop = asyncio.get_running_loop()

        def publish(text):
            if not silent:
                loop.call_soon_threadsafe(
                    self.send_response, self.iopub_socket, "stream",
                    {"name": "stdout", "text": text},
                )

        try:
            error = await asyncio.to_thread(self.magma.execute, code, publish)
        except SessionLost as exc:
            error = ("MagmaSessionLost", str(exc))
        except (OSError, pexpect.ExceptionPexpect) as exc:
            error = ("MagmaProcessError", str(exc))
        if error:
            name, message = error
            content = {"ename": name, "evalue": message, "traceback": [message]}
            if not silent:
                self.send_response(self.iopub_socket, "error", content)
            return {"status": "error", "execution_count": self.execution_count, **content}
        return reply

    async def do_complete(self, code, cursor_pos):
        start = cursor_pos
        while start and re.fullmatch(r"[A-Za-z_0-9]", code[start - 1]):
            start -= 1
        token = code[start:cursor_pos]
        result = {"status": "ok", "matches": [], "cursor_start": start,
                  "cursor_end": cursor_pos, "metadata": {}}
        if not IDENTIFIER.fullmatch(token) or self.magma.child is None or len(token) > 200:
            return result
        try:
            lines = (await asyncio.to_thread(
                self.magma.query, f'Completion("{token}", {len(token)});'
            )).splitlines()
            count = int(lines[0])
            if count > 0 and len(lines) == count + 3:
                offset, length = map(int, lines[1:3])
                if 0 <= offset <= offset + length <= len(token):
                    result.update(matches=lines[3:], cursor_start=start + offset,
                                  cursor_end=start + offset + length)
        except (ValueError, IndexError, SessionLost):
            pass
        return result

    async def do_inspect(self, code, cursor_pos, detail_level=0, omit_sections=()):
        for match in IDENTIFIER.finditer(code):
            if match.start() <= cursor_pos <= match.end():
                return {"status": "ok", "found": True, "data": help_data(match[0]),
                        "metadata": {}}
        return {"status": "ok", "found": False, "data": {}, "metadata": {}}
