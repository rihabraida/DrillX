from dataclasses import dataclass, field
from enum import StrEnum

class Status(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    AMBIGUOUS = "ambiguous"
    ERROR = "error"

@dataclass(frozen=True)
class Result:
    status: Status
    reason: str = ""
    version: str = ""

@dataclass(frozen=True)
class HardnessResult(Result):
    ucs_mpa: float | None = None
    mse_mpa: float | None = None
    hardness_class: str | None = None

@dataclass(frozen=True)
class LithologyResult(Result):
    candidates: tuple[str, ...] = ()
    signature_scores: dict[str, float] = field(default_factory=dict)
    model_scores: dict[str, float] = field(default_factory=dict)
    combined_scores: dict[str, float] = field(default_factory=dict)

@dataclass(frozen=True)
class AnomalyResult(Result):
    score: float | None = None
    anomalous: bool | None = None
    global_score: float | None = None
    abnormal_parameters: tuple[str, ...] = ()
    geology_status: str = "unavailable"

@dataclass(frozen=True)
class ChangeResult(Result):
    changed: bool | None = None
    relative_change: float | None = None
    absolute_change_mpa: float | None = None
    baseline_mpa: float | None = None
