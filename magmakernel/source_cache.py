from collections import OrderedDict
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


class CellSourceCache:
    def __init__(self, max_bytes=16 * 1024 * 1024, max_files=256):
        self.directory = TemporaryDirectory(prefix="jupyter-magma-")
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.entries = OrderedDict()
        self.latest = {}
        self.size = 0

    def close(self):
        self.directory.cleanup()

    @contextmanager
    def source(self, source, cell_id, execution_count=None):
        if not isinstance(cell_id, str) or not cell_id:
            cell_id = None
        prefix = f"{execution_count}-" if execution_count is not None else ""
        if len(source) > self.max_bytes or self.max_files == 0:
            with TemporaryDirectory(dir=self.directory.name) as directory:
                path = Path(directory, f"{prefix}cell.m")
                path.write_bytes(source)
                self.latest.pop(cell_id, None)
                yield path
            return

        key = (cell_id, sha256(source).digest())
        if key in self.entries:
            path, size, previous_count = self.entries[key]
            count = execution_count if execution_count is not None else previous_count
            self.entries[key] = (path, size, count)
            self.entries.move_to_end(key)
        else:
            # Keep the count with the path, even if the source is later evicted.
            path = Path(self.directory.name, f"{prefix}{uuid4().hex}.m")
            try:
                path.write_bytes(source)
            except OSError:
                path.unlink(missing_ok=True)
                raise
            self.entries[key] = (path, len(source), execution_count)
            self.size += len(source)
        if cell_id is not None:
            self.latest[cell_id] = key
        self.evict()
        yield path

    def execution_counts(self, backtrace):
        return {
            str(path): count
            for path, _, count in self.entries.values()
            if count is not None and str(path) in backtrace
        }

    def evict(self):
        while self.size > self.max_bytes or len(self.entries) > self.max_files:
            # Prefer the oldest superseded revision over the oldest entry overall.
            # The current source fits by itself and is the most recent entry.
            key = next(
                (key for key in self.entries
                 if key[0] is not None and self.latest.get(key[0]) != key),
                next(iter(self.entries)),
            )
            path, size, _ = self.entries[key]
            path.unlink(missing_ok=True)
            del self.entries[key]
            self.size -= size
            if self.latest.get(key[0]) == key:
                del self.latest[key[0]]
