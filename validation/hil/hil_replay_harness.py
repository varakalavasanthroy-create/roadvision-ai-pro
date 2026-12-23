"""Timestamped SIL replay through the same host C supervisor, renderer and gate as CTest."""
import hashlib
import os
import subprocess
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import Literal

import numpy as np

from pod.dual_imu_decoupler import AlignedPose, Extrinsics, ImuSample
from pod.mount import Mount
from pod.time_sync import PpsClock
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from protocol.link_transport import Bearer, Delivery, Receiver, Session
from validation.hil.evidence_schema import ROOT, EvidenceRecord, digest, record


@dataclass(frozen=True)
class Trace:
    # All sensor values are sampled at now_us unless an explicit offset is supplied.
    now_us: int
    sequence: int
    camera_bad: bool = False
    radar_blocked: bool = False
    hazard: Kind | None = Kind.FCW  # confirmed upstream track, or complete withdrawal
    speed_kmh: float = 60
    ttc_ms: int = 1800
    left_c: float = 38
    right_c: float = 38
    left_status: int = 1
    right_status: int = 1
    lux: float = 100
    bearer: Bearer | None = Bearer.WIFI
    delay_us: int = 0
    capture_age_us: int = 0
    authenticated: bool = True
    tasks: Literal["both", "safety", "stall"] = "both"
    pps_edge: tuple[int, int] | None = None
    pod_age_us: int = 0
    brow_age_us: int = 0
    pod_yaw_dps: float = 0
    brow_yaw_dps: float = 0
    remount_deg: float | None = None
    alignment_certain: bool = True
    brownout: bool = False
    heavy_rain: bool = False
    ota: Literal["none", "interrupted", "incompatible"] = "none"
    trigger_us: int | None = None


@dataclass(frozen=True)
class Expected:
    state: State
    hazards: tuple[Kind, ...]
    chime: str
    nits: float
    radio: str = "normal"
    accepted: bool = True
    compatible: bool = True


@dataclass(frozen=True)
class Observation:
    at_us: int
    output: Expected
    enabled: bool
    synced: bool
    head_eligible: bool
    guidance: str
    gpio_us: int | None
    simulated_dark_us: int | None
    measured_optical_us: None = None

    @property
    def extinction_us(self) -> int | None:
        if self.gpio_us is None or self.simulated_dark_us is None:
            return None
        return self.simulated_dark_us - self.gpio_us


def bridge() -> Path:
    configured = os.environ.get("ROADVISION_C_TEST_EXE")
    directory = Path(configured).resolve().parent if configured else ROOT / "build/glasses"
    path = directory / ("hil_bridge.exe" if os.name == "nt" else "hil_bridge")
    if not path.is_file():
        raise FileNotFoundError("build the host glasses CMake targets including hil_bridge")
    return path


def _head(row: Trace, mount: Mount) -> bool:
    # Each timestamped trace slice includes the immediately preceding 200 Hz pair.
    if not mount.enabled:
        return False
    axes = Extrinsics(np.eye(3), np.zeros(3))
    estimator = AlignedPose(mount, axes, axes, 0.1)
    a, b = row.now_us - row.pod_age_us, row.now_us - row.brow_age_us
    if min(a, b) < 5000:
        return False
    estimator.anchor(min(a, b) - 5000)

    def sample(t: int, rate: float) -> ImuSample:
        return ImuSample(t, np.array([0., 0., np.deg2rad(rate)]), np.zeros(3))

    result = None
    for offset in (-5000, 0):
        result = estimator.update(sample(a + offset, row.pod_yaw_dps),
                                  sample(b + offset, row.brow_yaw_dps), row.now_us + offset)
    return result is not None


def replay(rows: list[Trace]) -> list[Observation]:
    if not rows:
        raise ValueError("empty trace")
    clock = PpsClock()
    clock.edge(0, 0)
    clock.edge(1_000_000, 1_000_000)
    mount = Mount()
    gen = mount.attach("hatchback", "painted_metal", keyed=True, retained=True)
    mount.verify(gen, 0, 0, certain=True)
    session = Session(42)
    receiver = Receiver(session)
    lines: list[str] = []
    metadata: list[tuple[bool, bool, str, bool]] = []
    previous = 999_999
    for row in rows:
        now = row.now_us
        if now <= previous or min(row.delay_us, row.capture_age_us, row.pod_age_us,
                                  row.brow_age_us) < 0:
            raise ValueError("require ordered replay samples and nonnegative ages")
        previous = now
        if row.remount_deg is not None:
            gen = mount.attach("hatchback", "painted_metal", keyed=True, retained=True)
            mount.verify(gen, row.remount_deg, 0, certain=row.alignment_certain)
        synced = True
        try:
            if row.pps_edge is not None:
                clock.edge(*row.pps_edge)
            clock.aligned_us(now, now_us=now)
        except ValueError:
            synced = False
        head = synced and _head(row, mount)
        inhibited = not synced or not mount.enabled or (row.hazard == Kind.LANE and not head)
        flags = (int(row.camera_bad) | (int(row.radar_blocked) << 1)
                 | (int(inhibited) << 2) | (int(row.bearer == Bearer.BLE) << 3)
                 | (int(row.heavy_rain) << 4) | (int(row.brownout) << 5))
        tx = now - row.delay_us
        threats = () if row.hazard is None else (Threat(row.hazard, 99, 200, 300, 1500, row.ttc_ms),)
        wire = HazardPacket(row.sequence, tx, State.NOMINAL_FUSION, threats=threats,
                            session_id=42, observed_us=tx - row.capture_age_us).encode()
        authenticated = row.bearer is not None and row.authenticated
        tag = session.tag(wire) if authenticated else b""
        accepted = receiver.accept(Delivery(row.bearer or Bearer.WIFI, now, wire, tag), now)
        metadata.append((synced, head, mount.guidance, accepted))
        actions = {"both": 3, "safety": 1, "stall": 0}[row.tasks]
        ota = {"none": 0, "interrupted": 1, "incompatible": 2}[row.ota]
        lines.append(" ".join(map(str, (now, 42 if authenticated else 0, actions, flags,
                                        row.left_status, row.right_status, ota, row.speed_kmh,
                                        row.left_c, row.right_c, row.lux, wire.hex()))))
    output = subprocess.run([str(bridge())], input="\n".join(lines) + "\n",
                            capture_output=True, text=True, check=True).stdout
    results: list[Observation] = []
    for row, line, meta in zip(rows, output.splitlines(), metadata, strict=True):
        state, mask, chime, nits, radio, enable, accepted_c, compatible, decay = line.split()
        synced, head, guidance, accepted = meta
        if bool(int(accepted_c)) != accepted:
            raise AssertionError("C and Python receiver acceptance diverged")
        actual = Expected(State(int(state)), tuple(k for k in Kind if int(mask) & (1 << (k-1))),
                          ("silent", "left", "right", "center")[int(chime)], float(nits),
                          ("normal", "ble_only", "off")[int(radio)], accepted, bool(int(compatible)))
        enabled = bool(int(enable))
        dark = None
        if row.trigger_us is not None:
            if not results or not results[-1].enabled or not (
                    results[-1].at_us <= row.trigger_us <= row.now_us):
                raise ValueError("extinction requires an illuminated predecessor and valid trigger")
            if not enabled:
                dark = row.now_us + int(decay)
        results.append(Observation(row.now_us, actual, enabled, synced, head, guidance,
                                   row.trigger_us, dark))
    return results


@cache
def _revision() -> str:
    return digest([hashlib.sha256(bridge().read_bytes()).hexdigest(),
                   Path(__file__).read_text("utf8")])


def compare(case: str, rows: list[Trace], expected: list[Expected]) -> EvidenceRecord:
    req, hazard = {
        "HIL-01": ("C-08", "H-01"), "HIL-02": ("C-07", "H-01"),
        "HIL-03": ("C-11", "H-03"), "HIL-04": ("D6", "H-04"),
        "HIL-05": ("C-10", "H-05"), "HIL-06": ("D5", "H-05"),
        "HIL-07": ("C-08", "H-01"),
    }[case]
    actual = replay(rows)
    bad = sum(a.output != e or a.enabled != (e.nits > 0)
              or (a.gpio_us is not None and (a.extinction_us is None
                                             or not 0 <= a.extinction_us < 15_000))
              for a, e in zip(actual, expected, strict=True))
    artifact = [[asdict(r) for r in rows], [asdict(e) for e in expected],
                [asdict(a) for a in actual]]
    revision = _revision()
    return record(req, hazard, case, revision, bad, "0 mismatches, trigger to dark <15000 us",
                  len(rows), "FAIL" if bad else "PASS", artifact)
