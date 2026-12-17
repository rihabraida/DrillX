from dataclasses import dataclass
@dataclass(frozen=True)
class MaintenanceRecommendation:
    strategy: str
    message: str
    evidence: tuple[str, ...] = ()
