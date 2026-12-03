"""The session the sidecar is serving, as Unity's health check started it."""

from dataclasses import dataclass
from pathlib import Path

from .model import ModelSettings
from .triggers_log import TriggersLog


@dataclass
class Session:
    folder: Path
    condition: str
    log: TriggersLog
    # The model `proactive` calls; the same for every session the sidecar serves.
    model: ModelSettings
