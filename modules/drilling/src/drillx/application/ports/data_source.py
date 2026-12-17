from typing import Protocol, AsyncIterator
from drillx.domain.measurement import DrillingMeasurement
class DataSource(Protocol):
    def stream(self) -> AsyncIterator[DrillingMeasurement]: ...
