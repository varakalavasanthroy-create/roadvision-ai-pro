"""AWR2944 profile validation and radar health from explicit observables."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

from pod.silicon import BASELINES
from protocol.link_transport import RegulatoryComplianceError
from sim.physics.atmosphere import nonnegative
from sim.physics.geometry_ssd import radar_resolution_m


@dataclass(frozen=True)
class ChirpProfile:
    """Programmed up-chirp limits under G.S.R. 468(E), Rule 4(2).

    Installed antenna emissions and tolerances still require measurement.
    https://www.dot.gov.in/static/uploads/2026/06/d44ff2aec0505d538d9f3d51eba88936.pdf#page=6
    """

    start_ghz: float = 77.0
    bandwidth_ghz: float = 4.0
    average_eirp_dbm: float = 35.0
    peak_eirp_dbm: float = 40.0
    ramp_us: float = 80.0
    unwanted_dbm_mhz: float = -35.0
    frame_rate_hz: float = 40

    def __post_init__(self) -> None:
        fields = (
            self.start_ghz,
            self.bandwidth_ghz,
            self.ramp_us,
            self.frame_rate_hz,
            self.average_eirp_dbm,
            self.peak_eirp_dbm,
            self.unwanted_dbm_mhz,
        )
        try:
            if any(type(v) not in (float, int) or not isfinite(v) for v in fields):
                raise RegulatoryComplianceError("invalid radar profile values")
        except OverflowError as exc:
            raise RegulatoryComplianceError("invalid radar profile values") from exc
        if (
            self.frame_rate_hz not in (20, 40)
            or self.ramp_us <= 0
            or self.ramp_us * self.frame_rate_hz > 1e6
            or not 77 <= self.start_ghz < self.stop_ghz <= 81
            or not 0 < self.bandwidth_ghz <= 4
            or not isfinite(self.slope_mhz_per_us)
            or not self.average_eirp_dbm <= min(50, self.peak_eirp_dbm)
            or self.peak_eirp_dbm > 55
            or self.unwanted_dbm_mhz > -30
        ):
            raise RegulatoryComplianceError("profile outside Architecture C radar mask")

    @property
    def stop_ghz(self) -> float:
        return self.start_ghz + self.bandwidth_ghz

    @property
    def resolution_m(self) -> float:
        return radar_resolution_m(self.bandwidth_ghz * 1e9)

    @property
    def slope_mhz_per_us(self) -> float:
        return 1000 * self.bandwidth_ghz / self.ramp_us


def analytical_rf_screen() -> dict[str, float]:
    """Mirror the Hann chirp in 1 MHz bins. No installed antenna measurement."""
    cfg = BASELINES["awr2944"]
    n = 400000
    duration = 80e-6
    time = np.arange(n) / 5e9
    phase = np.pi * (cfg["bw_ghz"] * 1e9 / duration) * (time - duration / 2) ** 2
    signal = np.exp(1j * phase) * (0.5 - 0.5 * np.cos(2 * np.pi * time / duration))
    bins = (abs(np.fft.fftshift(np.fft.fft(signal))) ** 2).reshape(5000, -1).sum(axis=1)
    peak = float(cfg["tx_power_dbm"] + cfg["assumed_net_gain_dbi"])
    avg = float(peak + 10 * np.log10(np.mean(abs(signal) ** 2) * duration / 90e-6))
    dbm = avg + 10 * np.log10(bins / bins.sum() + np.finfo(float).eps)
    lo, hi = cfg["india_legal_band_ghz"]
    # FFT bins include guard bands on both sides. They are not the transmitted sweep.
    ghz = (lo + hi) / 2 + (np.arange(5000) - 2500 + 0.5) / 1000
    oob = float(dbm[(ghz < lo) | (ghz > hi)].max())
    if (
        avg > cfg["gsr_468e_avg_eirp_dbm"]
        or peak > cfg["gsr_468e_peak_eirp_dbm"]
        or oob > cfg["gsr_468e_oob_dbm_mhz"]
    ):
        raise RegulatoryComplianceError("exceeds configured RF screen")
    ChirpProfile(
        start_ghz=lo,
        bandwidth_ghz=cfg["bw_ghz"],
        average_eirp_dbm=avg,
        peak_eirp_dbm=peak,
        unwanted_dbm_mhz=oob,
    )
    return dict(
        peak_dbm=peak,
        avg_dbm=avg,
        worst_unwanted_dbm_per_mhz=oob,
        noise_floor_dbm=float(
            -174 + cfg["rx_noise_figure_db"] + 10 * np.log10(cfg["if_max_mhz"] * 1e6)
        ),
        sideband_dbc=float(cfg["phase_noise_1mhz_dbc_hz"] + 30),
    )


@dataclass(frozen=True)
class RadarHealth:
    wet_radome: bool
    blocked: bool
    wet_antenna_attenuation_db: float


def radar_health(
    reference_db: float, current_db: float, wet: bool, calibrated_reference_valid: bool = True
) -> RadarHealth:
    nonnegative(abs(reference_db), abs(current_db))
    drop_db = max(0.0, reference_db - current_db)
    waa = drop_db if wet else 0.0
    return RadarHealth(wet and waa >= 2, not calibrated_reference_valid or drop_db >= 8, waa)


def reject_near_field_clutter(range_m: float, rain_mm_h: float, corroborated: bool) -> bool:
    nonnegative(range_m, rain_mm_h)
    if corroborated or rain_mm_h == 0:
        return False
    return range_m <= (3 if rain_mm_h >= 25 else 2)


# TI SWRU587A p.3, AWR294x demo SDK >= 4.4. The bridge rate is a separate
# RoadVision profile, not TI's SDK <= 4.3 rate of 852272.
# https://www.ti.com/lit/ug/swru587a/swru587a.pdf#page=3
CFG_BAUD = 115200
DATA_BAUD = 3125000
BRIDGE_BAUD = 921600


def data_baud(value: int) -> int:
    """Match the installed demo. Explicit legacy USB bridge option."""
    if type(value) is not int or value not in (DATA_BAUD, BRIDGE_BAUD):
        raise ValueError("unsupported radar data UART")
    return value


@dataclass
class BlockageMonitor:
    """Maintenance telemetry only. Never delay or clear the independent 2 dB veto."""

    consecutive: int = 0
    last_us: int = -1
    events: int = 0
    active: bool = False
    status: str | None = None

    last_frame: int | None = None
    untrusted: bool = False

    def observe(
        self,
        at_us: int,
        drop_db: float,
        noise_rise_db: float,
        interference: bool,
        *,
        frame_id: int,
    ) -> bool:
        nonnegative(abs(drop_db), abs(noise_rise_db))
        # Count consecutive hardware frames, not exact equality of Linux poll times.
        # Use the wet latch's continuity limit for maintenance only. D1 is unchanged.
        step = 1 if self.last_frame is None else (frame_id - self.last_frame) & 0xFFFFFFFF
        stale = at_us <= self.last_us or not 0 < step < 2**31
        if step != 1 or at_us - self.last_us > 37500:
            self.consecutive = 0
        if not stale:
            self.last_frame, self.last_us = frame_id, at_us
        # A raised noise floor or interference must not be diagnosed as a film.
        self.untrusted = interference or noise_rise_db >= 2 or stale
        if self.untrusted:
            self.consecutive = 0
            self.status = "RADAR_INTERFERENCE_OR_STALE"
            return True
        self.consecutive = self.consecutive + 1 if drop_db >= 4 else 0
        if self.consecutive >= 3 and not self.active:
            self.events += 1
            self.active = True
        if drop_db <= 1:
            self.active = False
        self.status = "RADOME_WET_BLOCKAGE_DEGRADED" if self.active else None
        return self.active
