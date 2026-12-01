from threading import Condition


class SidebarDebugger:
    """Pass commands from Jupyter's control thread to the Magma worker."""

    def __init__(self):
        self.changed = Condition()
        self.armed = False
        self.error = None
        self.command = None
        self.ready = False
        self.output = ""
        self.source_counts = {}
        self.notify = None

    def state(self):
        with self.changed:
            return dict(armed=self.armed, error=self.error, ready=self.ready,
                        command=self.command, output=self.output, sourceCounts=self.source_counts)

    def arm(self, enabled):
        with self.changed:
            if enabled and self.error is not None:
                raise ValueError("Exit the debugger before changing its mode.")
            self.armed = enabled
            self.changed.notify()

    def begin(self, error, notify):
        with self.changed:
            if not self.armed or notify is None:
                return False
            self.error = error
            self.notify = notify
            return True

    def submit(self, command):
        with self.changed:
            if not self.ready or not self.armed:
                raise ValueError("Magma is not waiting for a sidebar command.")
            self.command = command
            self.ready = False
            self.output = ""
            self.source_counts = {}
            self.changed.notify()

    def append(self, text):
        # Keep large evaluations from indefinitely accumulating in the kernel.
        remaining = 65536 - len(self.output)
        if remaining >= 0:
            self.output += text[:remaining]
            if len(text) > remaining:
                self.output += "\n[Output truncated]\n"

    def wait_at_prompt(self, cancelled, execution_counts):
        with self.changed:
            self.ready = self.armed
            if self.ready:
                if self.command == "bt":
                    self.source_counts = execution_counts(self.output)
                self.notify(self.state())
            while self.ready and self.armed and not cancelled():
                self.changed.wait(timeout=0.1)
            self.ready = False
            if cancelled():
                return "quit"
            return self.command if self.armed else None

    def finish(self):
        with self.changed:
            if self.notify is None:
                return
            notify = self.notify
            self.error = self.command = self.notify = None
            self.ready = False
            self.output = ""
            self.source_counts = {}
            notify(self.state())
