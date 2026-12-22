"""AWR2944 profile validation and radar health from explicit observables."""
from dataclasses import dataclass

from protocol.link_transport import RegulatoryComplianceError
from sim.physics.atmosphere import nonnegative
from sim.physics.geometry_ssd import radar_resolution_m


@dataclass(frozen=True)
class ChirpProfile:
    start_ghz: float = 77.0
    bandwidth_ghz: float = 4.0
    average_eirp_dbm: float = 35.0
    peak_eirp_dbm: float = 40.0
    ramp_us: float = 80.0
    unwanted_dbm_mhz: float = -35.0
    frame_rate_hz: float = 40

    def __post_init__(self) -> None:
        try:
            nonnegative(self.start_ghz, self.bandwidth_ghz, self.ramp_us,
                        abs(self.average_eirp_dbm), abs(self.peak_eirp_dbm),
                        abs(self.unwanted_dbm_mhz))
        except ValueError as exc:
            raise RegulatoryComplianceError("invalid radar profile values") from exc
        if (self.frame_rate_hz not in (20, 40) or self.ramp_us * self.frame_rate_hz > 1e6
                or self.start_ghz < 77 or self.start_ghz + self.bandwidth_ghz > 81
                or not 0 < self.bandwidth_ghz <= 4 or self.ramp_us == 0
                or not self.average_eirp_dbm <= min(50, self.peak_eirp_dbm)
                or self.peak_eirp_dbm > 55 or self.unwanted_dbm_mhz > -30):
            raise RegulatoryComplianceError("profile outside Architecture C radar mask")

    @property
    def resolution_m(self) -> float:
        return radar_resolution_m(self.bandwidth_ghz * 1e9)

    @property
    def slope_mhz_per_us(self) -> float:
        return 1000 * self.bandwidth_ghz / self.ramp_us


@dataclass(frozen=True)
class RadarHealth:
    wet_radome: bool
    blocked: bool
    wet_antenna_attenuation_db: float


def radar_health(reference_db: float, current_db: float, wet: bool,
                 calibrated_reference_valid: bool = True) -> RadarHealth:
    nonnegative(abs(reference_db), abs(current_db))
    drop_db = max(0.0, reference_db - current_db)
    waa = drop_db if wet else 0.0
    return RadarHealth(wet and waa >= 2, not calibrated_reference_valid or drop_db >= 8, waa)


def reject_near_field_clutter(range_m: float, rain_mm_h: float, corroborated: bool) -> bool:
    nonnegative(range_m, rain_mm_h)
    if corroborated or rain_mm_h == 0:
        return False
    return range_m <= (3 if rain_mm_h >= 25 else 2)
