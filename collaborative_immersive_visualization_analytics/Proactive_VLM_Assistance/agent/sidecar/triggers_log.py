"""The session's triggers.jsonl, which only the sidecar writes: one line per request received."""

import json
import threading
from pathlib import Path
from typing import Any, Dict


class TriggersLog:
    def __init__(self, session_folder: Path):
        self.path = session_folder / "triggers.jsonl"
        self._lock = threading.Lock()

    def write(self, line: Dict[str, Any]) -> None:
        """Adds one line, flushed at once, so a crash loses nothing written. Lines never interleave."""
        text = json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock, open(self.path, "a", encoding="utf-8", newline="\n") as f:
            f.write(text)
