import asyncio
import os
import re
from html import escape
from importlib.metadata import version
from urllib.parse import urlencode

import pexpect
from ipykernel.kernelbase import Kernel

from .session import DEBUG_PROMPT, MagmaSession, SessionLost, valid_debug_input


HANDBOOK = "https://magma.maths.usyd.edu.au/magma/handbook/"
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z_0-9]*")


def help_data(term, *, open_pane=False):
    local = os.environ.get("MAGMA_JUPYTER_HANDBOOK_URL")
    if local:
        url = local + "search.html?" + urlencode({"q": term}) if term else local + "index.html"
    else:
        query = urlencode({"chapters": 1, "examples": 1, "intrinsics": 1, "query": term})
        url = f"{HANDBOOK}search?{query}"
    link = url + "#magma-handbook-pane" if local and open_pane else url
    return {
        "text/plain": f"Magma help for {term}: {url}",
        "text/html": f'<a target="_blank" rel="noopener" href="{escape(link, quote=True)}">Magma help for {escape(term)}</a>',
    }


class MagmaKernel(Kernel):
    implementation = "magmakernel"
    implementation_version = version("magmakernel")
    language_info = {"name": "magma", "mimetype": "text/x-magma", "codemirror_mode": "magma", "file_extension": ".m"}
    help_links = [{"text": "Magma Handbook", "url": HANDBOOK}]

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        local = os.environ.get("MAGMA_JUPYTER_HANDBOOK_URL")
        if local:
            self.help_links = [{"text": "Magma Handbook", "url": local + "index.html"}]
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

    async def do_debug_request(self, request):
        command = request.get("command")
        args = request.get("arguments", {})
        reply = dict(type="response", command=command, request_seq=request.get("seq", 0),
                     seq=0, success=True)
        try:
            if command == "magmaSidebarArm":
                self.magma.sidebar.arm(args.get("enabled") is True)
            elif command == "magmaSidebarCommand":
                line = args.get("line")
                if not (isinstance(line, str) and valid_debug_input(line)
                        and re.fullmatch(r"bt|id|list(?: [1-9][0-9]{0,5})?|quit|frame [0-9]+|print .+", line)):
                    raise ValueError("Invalid Magma debugger command.")
                self.magma.sidebar.submit(line)
            elif command != "magmaSidebarState":
                raise ValueError("Unsupported debugger request.")
            reply["body"] = self.magma.sidebar.state()
        except ValueError as exc:
            reply.update(success=False, message=str(exc))
        return reply

    async def read_debug_input(self, ident, parent):
        # The shell loop owns the stdin socket. Poll without blocking so the
        # worker can cancel this request when Magma is interrupted or exits.
        while self.stdin_socket.poll(0):
            self.stdin_socket.recv_multipart()
        request = self.session.send(
            self.stdin_socket, "input_request",
            {"prompt": DEBUG_PROMPT, "password": False}, parent=parent, ident=ident,
        )
        while True:
            try:
                sender, reply = self.session.recv(self.stdin_socket)
            except (ValueError, TypeError):
                self.log.warning("Invalid debugger input reply", exc_info=True)
            else:
                if sender == ident and reply and reply["msg_type"] == "input_reply":
                    reply_to = reply["parent_header"].get("msg_id")
                    value = reply["content"].get("value")
                    if reply_to in (None, request["msg_id"]) and isinstance(value, str):
                        return value
            await asyncio.sleep(0.05)

    async def do_execute(
        self, code, silent, store_history=True, user_expressions=None,
        allow_stdin=False, *, cell_meta=None, cell_id=None,
    ):
        reply = {"status": "ok", "execution_count": self.execution_count, "user_expressions": {}}
        if not code or code.isspace():
            return reply
        help_code = code.lstrip()
        if help_code.startswith("?"):
            if not silent:
                term = help_code[1:].strip()
                metadata = {}
                if os.environ.get("MAGMA_JUPYTER_HANDBOOK_URL"):
                    metadata["magma_handbook_query"] = term
                self.send_response(self.iopub_socket, "display_data", {
                    "data": help_data(term),
                    "metadata": metadata,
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

        request_debug_input = None
        sidebar_notify = None
        if not silent:
            def sidebar_notify(state):
                loop.call_soon_threadsafe(
                    self.send_response, self.iopub_socket, "debug_event",
                    {"type": "event", "event": "magmaSidebarState", "seq": 0, "body": state},
                )

        if allow_stdin and not silent:
            ident = self._get_shell_context_var(self._shell_parent_ident)
            parent = self.get_parent("shell")

            def request_debug_input():
                return asyncio.run_coroutine_threadsafe(self.read_debug_input(ident, parent), loop)

        try:
            error = await asyncio.to_thread(
                self.magma.execute, code, publish, cell_id, request_debug_input, sidebar_notify,
                execution_count=self.execution_count if store_history and not silent else None,
            )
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
                return {"status": "ok", "found": True, "data": help_data(match[0], open_pane=True),
                        "metadata": {}}
        return {"status": "ok", "found": False, "data": {}, "metadata": {}}
