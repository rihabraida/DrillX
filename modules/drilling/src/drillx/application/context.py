from dataclasses import dataclass, field
from drillx.domain.measurement import DrillingMeasurement
from drillx.domain.results import Result
from drillx.domain.alert import Alert
from drillx.domain.maintenance import MaintenanceRecommendation

@dataclass
class ProcessingContext:
    measurement: DrillingMeasurement
    features: dict[str, float] = field(default_factory=dict)
    results: dict[str, Result] = field(default_factory=dict)
    alerts: list[Alert] = field(default_factory=list)
    recommendations: list[MaintenanceRecommendation] = field(default_factory=list)
    capabilities: set[str] = field(default_factory=lambda: {"measurement"})
    quality_flags: list[str] = field(default_factory=list)
    operating_state: str = "unknown"
