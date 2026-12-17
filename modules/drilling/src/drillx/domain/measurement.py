from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Mapping
from math import isfinite

@dataclass(frozen=True)
class DrillingMeasurement:
    measurement_id: str
    machine_id: str
    borehole_id: str
    depth_from: float
    depth_to: float
    timestamp: datetime
    parameters: Mapping[str, float | None]

    def __post_init__(self):
        if not all((self.measurement_id, self.machine_id, self.borehole_id)):
            raise ValueError("Identifiers required")
        if self.timestamp.utcoffset() is None:
            raise ValueError("Timezone-aware timestamp required")
        if not all(map(isfinite, (self.depth_from, self.depth_to))) or not 0 <= self.depth_from < self.depth_to:
            raise ValueError("Invalid depth interval")
        for key, value in self.parameters.items():
            if not isinstance(key, str) or not key:
                raise ValueError("Invalid parameter identifier")
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value)):
                raise ValueError(f"Invalid numeric value: {key}")
        object.__setattr__(self, "parameters", MappingProxyType(dict(self.parameters)))
