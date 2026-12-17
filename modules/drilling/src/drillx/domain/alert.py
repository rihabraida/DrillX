from dataclasses import dataclass
from enum import StrEnum
class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"
@dataclass(frozen=True)
class Alert:
    code: str
    severity: Severity
    message: str
