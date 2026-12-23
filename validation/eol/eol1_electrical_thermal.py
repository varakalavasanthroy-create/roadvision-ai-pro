"""Mocked electrical fixture with host firmware checks and batch-scoped identities."""
from collections.abc import Callable
from dataclasses import asdict, dataclass

from protocol.link_transport import Bearer
from sim.physics.thermal_battery import preventive_power_w
from validation.eol.unit_traceability_bundle import Signer, StationResult, Unit, finish
from validation.hil.hil_replay_harness import Trace, replay


@dataclass(frozen=True)
class Reading:
    device_id: str
    electrical_safe: bool
    active_w: float
    ambient_c: float
    rail_min_v: float
    rail_max_v: float
    reverse_protected: bool
    transients_ok: bool
    tmp112_ok: bool


def run(unit: Unit, read: Callable[[], Reading], provisioned: set[str],
        sign: Signer) -> StationResult:
    r = read()
    cap = preventive_power_w(r.ambient_c)
    checks = {
        "device": r.device_id == unit.serial and unit.serial not in provisioned,
        "electrical": r.electrical_safe is True,
        "power": 0.50 <= r.active_w <= min(0.65, cap),
        "rail_sweep": r.rail_min_v == 9 and r.rail_max_v == 32,
        "reverse": r.reverse_protected is True,
        "transients": r.transients_ok is True,
        "sensors": r.tmp112_ok is True,
    }
    if all(checks.values()):
        dim, audio, shutdown = replay([
            Trace(1_000_000+i*1000, i+1, left_c=t, bearer=Bearer.BLE)
            for i, t in enumerate((41.5, 42.3, 43.0))
        ])
        checks.update(dim=dim.output.radio == "ble_only" and dim.output.nits == 7.5,
                      audio=not audio.enabled and audio.output.chime != "silent",
                      shutdown=shutdown.output.radio == "off" and not shutdown.enabled
                      and shutdown.output.chime == "silent")
    result = finish(unit, "EOL-1", __file__, "C-10", "H-05", asdict(r), checks, sign)
    if result.evidence.disposition == "PASS":
        provisioned.add(unit.serial)
    return result
