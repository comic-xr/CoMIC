"""The recordings folder as the sidecar's container sees it (compose.yaml): Unity gives each session's folder as a
Windows path, and the container has the one folder sessions are recorded in mounted elsewhere."""

from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from typing import Optional


@dataclass(frozen=True)
class RecordingsMount:
    """The recordings folder on the PC, `host`, as Unity names it, mounted in the container at `container`."""

    host: str
    container: str

    def session_folder(self, given: str) -> Optional[Path]:
        """Where the container sees the session folder Unity gave as `given`; None when it isn't in `host`."""
        try:
            inside = PureWindowsPath(given).relative_to(PureWindowsPath(self.host))
        except ValueError:
            return None
        # Unity gives a full path, so `..` would only climb out of the mount.
        if ".." in inside.parts:
            return None
        return Path(self.container).joinpath(*inside.parts)

    def outside(self, given: str) -> str:
        """Why the session folder Unity gave as `given` can't be used, as one sentence."""
        return ("The session folder " + given + " isn't in " + self.host + ", the recordings folder the sidecar's "
                "container has mounted. Set RECORDINGS in .env to the folder it's in, and run docker compose up again.")
