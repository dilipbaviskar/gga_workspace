"""One JSON line per decision: cheap, greppable, and the basis of every offline comparison."""
from __future__ import annotations
import json
import os
import threading
import time


class Telemetry:
    def __init__(self, enabled: bool, directory: str):
        self.enabled, self.fh = enabled, None
        self._lock = threading.Lock()
        if enabled:
            try:
                os.makedirs(directory, exist_ok=True)
                self.fh = open(os.path.join(directory, f'agent_{int(time.time())}_{os.getpid()}.jsonl'), 'a', buffering=1)
            except OSError:
                self.fh = None

    def write(self, **rec):
        with self._lock:
            if self.fh:
                try:
                    self.fh.write(json.dumps(rec, default=str) + '\n')
                except (TypeError, ValueError, OSError):
                    pass
