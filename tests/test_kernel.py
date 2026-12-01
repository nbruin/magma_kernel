"""Integration tests for an installed magmakernel kernelspec and real Magma."""

import unittest
from time import monotonic

from jupyter_client import KernelManager


class KernelTest(unittest.TestCase):
    def setUp(self):
        self.manager = KernelManager(kernel_name="magmakernel", transport="ipc")
        self.manager.start_kernel()
        self.addCleanup(self.manager.shutdown_kernel)
        self.client = self.manager.client()
        self.client.start_channels()
        self.addCleanup(self.client.stop_channels)
        self.client.wait_for_ready(timeout=25)

    def reply(self, message_id):
        deadline = monotonic() + 15
        while True:
            message = self.client.get_shell_msg(timeout=max(0, deadline - monotonic()))
            if message["parent_header"].get("msg_id") == message_id:
                return message["content"]

    def events(self, message_id):
        deadline = monotonic() + 15
        while True:
            message = self.client.get_iopub_msg(timeout=max(0, deadline - monotonic()))
            if message["parent_header"].get("msg_id") != message_id:
                continue
            kind, content = message["msg_type"], message["content"]
            if kind == "status" and content["execution_state"] == "idle":
                return
            yield kind, content

    def execute(self, code, **kwargs):
        message_id = self.client.execute(code, **kwargs)
        return self.reply(message_id), list(self.events(message_id))

    def assert_output(self, code, expected):
        reply, events = self.execute(code)
        self.assertEqual(reply["status"], "ok", reply)
        output = "".join(content["text"] for kind, content in events if kind == "stream")
        self.assertEqual(output.strip(), expected)

    def test_state_long_lines_and_multiline_cells(self):
        self.assert_output('value := "' + "x" * 10000 + '"; // trailing comment', "")
        self.assert_output("#value", "10000")
        self.assert_output("for i in [1..2] do\n print i;\nend for;", "1\n2")

    def test_structured_errors_and_queue(self):
        failed = self.client.execute('Sleep(1); error "deliberate failure";', stop_on_error=True)
        queued = self.client.execute("queued_cell := 99;")
        self.assertEqual(self.reply(failed)["status"], "error")
        self.assertTrue(any(kind == "error" for kind, _ in self.events(failed)))
        self.assertIn(self.reply(queued)["status"], {"aborted", "abort"})
        reply, _ = self.execute("1 + ;")
        self.assertEqual(reply["status"], "error")
        self.assert_output("assigned queued_cell;", "false")
        self.assert_output("1 + 1;", "2")

    def test_source_is_available_after_cell_execution(self):
        self.assert_output(
            "\n\nfunction cached_inverse(n)\n    return 1/n;\nend function;",
            "",
        )
        reply, events = self.execute("cached_inverse(0);")
        self.assertEqual(reply["status"], "error")
        output = "".join(content["text"] for kind, content in events if kind == "stream")
        self.assertIn("line 4, column", output)
        self.assertIn("return 1/n;", output)

    def start_debugger(self, allow_stdin=True):
        self.assert_output(
            "function broken(n)\n"
            "    k := n + 41;\n"
            "    return 1/n;\n"
            "end function;\n"
            "function outer(n)\n"
            "    k := n + 101;\n"
            "    return broken(n);\n"
            "end function;\n"
            "saved := 19;\n"
            "SetDebugOnError(true);",
            "",
        )
        return self.client.execute("outer(0);", allow_stdin=allow_stdin)

    def assert_debug_prompt(self, message_id):
        request = self.client.get_stdin_msg(timeout=5)
        self.assertEqual(request["parent_header"]["msg_id"], message_id)
        self.assertEqual(request["msg_type"], "input_request")
        self.assertEqual(request["content"], {"prompt": "debug> ", "password": False})
        return request

    def test_debugger_stdin(self):
        message_id = self.start_debugger()
        for command in ("bt", "id", "p k", "frame 1", "p k", "p 1/0", "quit"):
            request = self.assert_debug_prompt(message_id)
            if command == "frame 1":
                # JupyterLab includes the input request header in its reply.
                reply = self.client.session.msg("input_reply", {"value": command}, parent=request)
                self.client.stdin_channel.send(reply)
            else:
                self.client.input(command)
        reply = self.reply(message_id)
        self.assertEqual(reply["ename"], "MagmaError")
        self.assertIn("Division by zero", reply["evalue"])
        output = "".join(content["text"] for kind, content in self.events(message_id) if kind == "stream")
        self.assertIn("#0 *broken(", output)
        self.assertIn("\n41\n", output)
        self.assertIn("\n101\n", output)
        self.assertIn("Illegal zero denominator", output)
        self.assert_output("saved;", "19")

    def test_debugger_exits_without_stdin(self):
        message_id = self.start_debugger(allow_stdin=False)
        self.assertEqual(self.reply(message_id)["ename"], "MagmaError")
        self.assert_output("saved;", "19")

    def test_interrupt_while_waiting_at_debugger_prompt(self):
        message_id = self.start_debugger()
        self.assert_debug_prompt(message_id)
        self.manager.interrupt_kernel()
        self.assertEqual(self.reply(message_id)["ename"], "KeyboardInterrupt")
        self.assert_output("saved;", "19")

    def test_help_completion_and_silence(self):
        info = self.reply(self.client.kernel_info())
        self.assertEqual(info["supported_features"], [])
        self.assertEqual(info["language_info"]["mimetype"], "text/x-magma")
        self.assertEqual(info["language_info"]["codemirror_mode"], "magma")
        self.assertIn("Factorization", self.reply(self.client.complete("Factoriz", 8))["matches"])
        inspection = self.reply(self.client.inspect("Factorization", 5))
        self.assertTrue(inspection["found"])
        _, events = self.execute("?Factorization", silent=True)
        self.assertFalse(any(kind == "display_data" for kind, _ in events))

    def test_interrupt_and_streaming(self):
        self.assert_output("saved := 41;", "")
        message_id = self.client.execute('print "started"; Sleep(12); print "finished";')
        events = self.events(message_id)
        for kind, content in events:
            if kind == "stream" and "started" in content["text"]:
                self.assertNotIn("finished", content["text"])
                self.manager.interrupt_kernel()
                break
        else:
            self.fail("Did not receive streaming output")
        list(events)
        reply = self.reply(message_id)
        self.assertEqual(reply.get("ename"), "KeyboardInterrupt", reply)
        self.assert_output("saved + 1;", "42")

    def test_exit_and_recovery(self):
        self.assert_output("saved := 41;", "")
        reply, _ = self.execute("quit;")
        self.assertEqual(reply.get("ename"), "MagmaSessionLost", reply)
        self.assert_output("assigned saved;", "false")
        self.assert_output("2 + 2;", "4")


if __name__ == "__main__":
    unittest.main()
