"""SIL_HARNESS_PASS assertions on synthetic traces, real host C state transitions."""
from dataclasses import asdict, replace
from typing import Any

import pytest

from protocol.hazard_packet import Kind, State
from protocol.link_transport import Bearer
from validation.hil.evidence_schema import SIL, record
from validation.hil.hil_replay_harness import Expected, Trace, compare, replay

T = 1_000_000
FIRST = Trace(T, 1)
ON = Expected(State.NOMINAL_FUSION, (Kind.FCW,), "right", 15)
DARK = Expected(State.CRITICAL_FAULT, (), "silent", 0)
EMPTY = Expected(State.NOMINAL_FUSION, (), "silent", 0)


def check(case: str, rows: list[Trace], expected: list[Expected]) -> None:
    ev = compare(case, rows, expected)
    assert ev.disposition == "PASS" and ev.evidence_type == SIL, replay(rows)


def test_exact_record_and_integrity() -> None:
    ev = record("D2", "H-01", "HIL-01", "fixture", 8, "<15 ms", 1, "PASS", [1])
    assert len(asdict(ev)) == 13 and ev.verify([1]) and not ev.verify([2])
    assert not replace(ev, measured_value=100).verify([1])
    invalid: Any
    for field, invalid in (("disposition", "OK"), ("sample_count", 0),
                           ("evidence_digest", "x"), ("reviewer", ""),
                           ("measurement_uncertainty", -1), ("measured_value", float("nan"))):
        with pytest.raises(ValueError):
            replace(ev, **{field: invalid})
    assert replace(ev, disposition="FAIL").disposition == "FAIL"
    assert replace(ev, disposition="BLOCKED").disposition == "BLOCKED"
    assert replace(ev, disposition="INCONCLUSIVE").disposition == "INCONCLUSIVE"


@pytest.mark.parametrize("frozen", [True, False])
def test_hil_01_independent_stall(frozen: bool) -> None:
    stalled = Trace(T+5000, 2, tasks="stall" if frozen else "safety", trigger_us=T)
    check("HIL-01", [FIRST, stalled], [ON, DARK])
    out = replay([FIRST, stalled])[-1]
    assert out.output.accepted and out.extinction_us == 8000 and out.measured_optical_us is None
    late = replace(stalled, now_us=T+12000)
    assert compare("HIL-01", [FIRST, late], [ON, DARK]).disposition == "FAIL"


def test_hil_02_expiry_wrap_recovery_and_withdrawal() -> None:
    late = Trace(T+150001, 2, bearer=Bearer.BLE, delay_us=150001, trigger_us=T+150001)
    check("HIL-02", [FIRST, late, Trace(T+151000, 3, authenticated=False),
                     Trace(T+152000, 4, bearer=Bearer.USB)],
          [ON, replace(DARK, accepted=False), replace(DARK, accepted=False), ON])
    check("HIL-02", [FIRST, replace(late, bearer=None), Trace(T+151000, 3)],
          [ON, replace(DARK, accepted=False), ON])
    check("HIL-02", [FIRST, Trace(T+1000, 2, hazard=None),
                     Trace(T+2000, 1, bearer=Bearer.BLE, delay_us=2000),
                     Trace(T+3000, 2**32-1, hazard=None), Trace(T+4000, 0)],
          [ON, EMPTY, replace(EMPTY, accepted=False), EMPTY, replace(EMPTY, accepted=False)])
    check("HIL-02", [FIRST, Trace(2*T, 2, pps_edge=(2*T, 4*T)),
                     Trace(2*T+1, 3), Trace(3*T, 4, pps_edge=(3*T, 5*T))],
          [ON, DARK, DARK, ON])


def test_hil_03_optical_radar_and_dual_loss() -> None:
    check("HIL-03", [FIRST, Trace(T+1000, 2, camera_bad=True),
                     Trace(T+2000, 3, radar_blocked=True, hazard=Kind.LANE),
                     Trace(T+3000, 4, camera_bad=True, radar_blocked=True, trigger_us=T+3000)],
          [ON, replace(ON, state=State.VISION_DEGRADED),
           Expected(State.RADAR_BLOCKED, (Kind.LANE,), "silent", 15), DARK])


def test_hil_04_tunnel_and_stale_imu() -> None:
    rows = [Trace(41*T-1, 1), Trace(41*T, 2)]
    check("HIL-04", rows, [ON, DARK])
    assert [x.synced for x in replay(rows)] == [True, False]
    for age in (1000, 10001):
        rows = [Trace(T, 1, brow_age_us=age, hazard=Kind.LANE)]
        check("HIL-04", rows, [DARK])
        assert not replay(rows)[0].head_eligible


def test_hil_05_local_overrides() -> None:
    hot = Trace(T+1000, 2, left_c=41.5, bearer=Bearer.BLE)
    dim = replace(ON, nits=7.5, radio="ble_only")
    check("HIL-05", [FIRST, hot, replace(hot, now_us=T+2000, sequence=3, left_c=42.3),
                     replace(hot, now_us=T+3000, sequence=4, left_c=43)],
          [ON, dim, replace(dim, nits=0), replace(DARK, radio="off")])
    check("HIL-05", [FIRST, replace(hot, lux=0)], [ON, replace(dim, nits=0)])
    for fault in [replace(FIRST, left_status=2), replace(FIRST, right_status=3),
                  replace(FIRST, right_c=29)]:
        check("HIL-05", [fault], [replace(DARK, radio="off")])
    for fault in [replace(FIRST, lux=-1), replace(FIRST, brownout=True)]:
        check("HIL-05", [FIRST, replace(fault, now_us=T+1000, sequence=2, trigger_us=T+1000)],
              [ON, DARK])


def test_hil_06_remount() -> None:
    for angle, certain in [(2, True), (0, False)]:
        rows = [FIRST, Trace(T+1000, 2, remount_deg=angle, alignment_certain=certain),
                Trace(T+2000, 3), Trace(T+3000, 4, remount_deg=0)]
        check("HIL-06", rows, [ON, DARK, DARK, ON])
        assert "Reposition" in replay(rows)[1].guidance


def test_hil_07_update_recovery() -> None:
    check("HIL-07", [replace(FIRST, ota="interrupted"),
                     Trace(T+1000, 2, ota="incompatible")], [ON, replace(DARK, compatible=False)])
    assert compare("HIL-07", [FIRST], [DARK]).disposition == "FAIL"
