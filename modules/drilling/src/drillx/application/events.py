from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4
from typing import Protocol
@dataclass(frozen=True)
class Event:
    kind: str
    measurement_id: str
    machine_id: str
    borehole_id: str
    event_id: str = field(default_factory=lambda: str(uuid4()))
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    schema_version: int = 1
class EventPublisher(Protocol):
    def publish(self, event: Event) -> tuple[Exception, ...]: ...
