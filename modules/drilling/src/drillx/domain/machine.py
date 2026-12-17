from dataclasses import dataclass
@dataclass(frozen=True)
class MachineConfiguration:
    machine_id: str
    outer_diameter_m: float
    inner_diameter_m: float
    efficiency: float
    def __post_init__(self):
        if not 0 <= self.inner_diameter_m < self.outer_diameter_m or not 0 < self.efficiency <= 1:
            raise ValueError("Invalid machine geometry or efficiency")
