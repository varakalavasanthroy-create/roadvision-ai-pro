"""Mocked reference-target survey and installed RF screening against project limits."""

from collections.abc import Callable
from dataclasses import asdict, dataclass

from pod.mount import Mount
from pod.radar_fmcw import ChirpProfile
from protocol.link_transport import RegulatoryComplianceError, validate_wifi
from validation.eol.unit_traceability_bundle import Signer, StationResult, Unit, finish


@dataclass(frozen=True)
class Reading:
    reference_yaw: float
    reference_pitch: float
    observed_yaw: float
    observed_pitch: float
    survey_valid: bool
    vehicle: str
    material: str
    keyed: bool
    retained: bool
    start_ghz: float
    bandwidth_ghz: float
    average_dbm: float
    peak_dbm: float
    unwanted_dbm_mhz: float
    country: str
    center_mhz: int
    width_mhz: int
    dfs_enabled: bool
    average_rbw_mhz: float
    peak_rbw_mhz: float
    average_detector: str
    peak_detector: str
    average_integrated: bool
    peak_integrated: bool
    full_band_sweep: bool


def run(unit: Unit, read: Callable[[], Reading], sign: Signer) -> StationResult:
    r = read()
    yaw = (r.observed_yaw - r.reference_yaw + 180) % 360 - 180
    pitch = r.observed_pitch - r.reference_pitch
    mount = Mount()
    gen = mount.attach(r.vehicle, r.material, keyed=r.keyed, retained=r.retained)
    checks = {
        "mount_and_boresight": mount.verify(gen, yaw, pitch, certain=r.survey_valid),
        "region": r.country == "IN" and r.dfs_enabled is False,
    }
    try:
        validate_wifi(r.center_mhz, r.width_mhz)
        checks["channel"] = True
    except RegulatoryComplianceError:
        checks["channel"] = False
    try:
        ChirpProfile(
            start_ghz=r.start_ghz,
            bandwidth_ghz=r.bandwidth_ghz,
            average_eirp_dbm=r.average_dbm,
            peak_eirp_dbm=r.peak_dbm,
            unwanted_dbm_mhz=r.unwanted_dbm_mhz,
        )
        checks["radar"] = True
    except RegulatoryComplianceError:
        checks["radar"] = False
    # REG-001 p.7. Peak is the highest bin across the sweep, not a power sum.
    checks["detector_method"] = (
        type(r.average_rbw_mhz) in (int, float)
        and type(r.peak_rbw_mhz) in (int, float)
        and r.average_rbw_mhz == r.peak_rbw_mhz == 1.0
        and r.average_detector == "average"
        and r.peak_detector == "peak"
        and r.average_integrated is True
        and r.peak_integrated is False
        and r.full_band_sweep is True
    )
    readings = asdict(r)
    readings.update(yaw_residual_deg=yaw, pitch_residual_deg=pitch)
    return finish(unit, "EOL-3", __file__, "C-14", "H-03", readings, checks, sign)
