"""D5 attachment generation. A removal or failed check revokes all previous evidence."""
from dataclasses import dataclass, field
from math import isfinite

MATERIALS = ("painted_metal", "aluminum", "FRP")
VEHICLES = ("hatchback", "SUV", "truck")


@dataclass
class Mount:
    generation: int = field(default=0, init=False)
    mount_class: tuple[str, str] | None = field(default=None, init=False)
    enabled: bool = field(default=False, init=False)
    guidance: str = field(default="Attach and verify pod", init=False)

    def remove(self) -> None:
        self.generation += 1
        self.enabled = False
        self.mount_class = None
        self.guidance = "Reposition pod and verify alignment"

    def attach(self, vehicle: str, material: str, *, keyed: bool, retained: bool) -> int:
        self.remove()
        # retained denotes the independently confirmed 120 km/h equivalent restraint.
        if vehicle in VEHICLES and material in MATERIALS and keyed is True and retained is True:
            self.mount_class = (vehicle, material)
            self.guidance = "Awaiting automatic alignment"
        return self.generation

    def verify(self, generation: int, yaw_deg: float, pitch_deg: float, *, certain: bool) -> bool:
        if (generation != self.generation or self.mount_class is None or certain is not True
                or not all(isfinite(v) and abs(v) <= 0.5 for v in (yaw_deg, pitch_deg))):
            self.remove()
            return False
        self.enabled = True
        self.guidance = ""
        return True

    def impact(self) -> None:
        self.remove()
