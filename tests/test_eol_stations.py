"""MOCKED_STATION_PASS fixtures. Temporary OpenSSL Ed25519 keys, no device access."""
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest

from validation.eol import eol1_electrical_thermal as electrical
from validation.eol import eol2_optics_blanking as optics
from validation.eol import eol3_radar_camera_rf_mount as rf
from validation.eol import eol4_firmware_ota_integration as firmware
from validation.eol.unit_traceability_bundle import STATIONS, Unit, assemble
from validation.hil.evidence_schema import MOCK, digest

UNIT = Unit("SIL-01", "mock-C", digest({"reference": 1}), "v2",
            (("radar", "lot-a"), ("display", "lot-b")))
POWER = electrical.Reading(UNIT.serial, True, .5625, 38, 9, 32, True, True, True)
LIGHT = optics.Reading(True, 85, 3, .8, .6, .6, .6, 5, 15, 1500, 0, 100, 15098, 1)
RF = rf.Reading(0, 0, .5, -.5, True, "SUV", "FRP", True, True,
                77, 4, 50, 55, -30, "IN", 5180, 20, False,
                1, 1, "average", "peak", True, False, True)


def local_openssl() -> str:
    found = shutil.which("openssl")
    if found:
        return found
    git = shutil.which("git")
    if git:
        bundled = Path(git).resolve().parents[1] / "usr/bin/openssl.exe"
        if bundled.is_file():
            return str(bundled)
    raise RuntimeError("local OpenSSL 3 is required for station signature tests")


class TestAuthority:
    __test__ = False

    def __init__(self, path: Path):
        self.root = path
        path.mkdir()
        self.tool = local_openssl()
        self.command("genpkey", "-algorithm", "ED25519", "-out", "private.pem")
        self.command("pkey", "-in", "private.pem", "-pubout", "-out", "public.pem")

    def command(self, *args: str, check: bool = True) -> int:
        return subprocess.run([self.tool, *args], cwd=self.root, capture_output=True,
                              check=check).returncode

    def sign(self, message: bytes) -> str:
        (self.root / "input").write_bytes(message)
        self.command("pkeyutl", "-sign", "-rawin", "-inkey", "private.pem",
                     "-in", "input", "-out", "sig")
        return (self.root / "sig").read_bytes().hex()

    def verify(self, message: bytes, signature: str) -> bool:
        if len(signature) != 128:
            return False
        (self.root / "input").write_bytes(message)
        (self.root / "sig").write_bytes(bytes.fromhex(signature))
        return self.command("pkeyutl", "-verify", "-pubin", "-inkey", "public.pem",
                            "-rawin", "-in", "input", "-sigfile", "sig", check=False) == 0


@pytest.fixture(scope="module")
def keys() -> Iterator[dict[str, TestAuthority]]:
    with TemporaryDirectory() as tmp:
        yield {name: TestAuthority(Path(tmp) / name) for name in (*STATIONS, "issuer")}


def mock_sign(data: bytes) -> str:
    # For isolated threshold tests only. Batch verification requires the trusted verifier.
    return "mock-result"


@pytest.mark.parametrize("change", [
    {"device_id": "other"}, {"electrical_safe": False}, {"active_w": .499},
    {"active_w": .6501, "ambient_c": 25}, {"active_w": .563}, {"ambient_c": 45},
    {"rail_min_v": 9.01}, {"rail_max_v": 31.99}, {"reverse_protected": False},
    {"transients_ok": False}, {"tmp112_ok": False},
])
def test_eol1_reject(change: dict[str, Any]) -> None:
    ids: set[str] = set()
    r = electrical.run(UNIT, lambda: replace(POWER, **change), ids, mock_sign)
    assert r.evidence.disposition == "FAIL" and not ids


@pytest.mark.parametrize("watts", [0.50, 0.65])
def test_unique_provisioning(watts: float) -> None:
    ids: set[str] = set()
    reading = replace(POWER, ambient_c=25, active_w=watts)
    assert electrical.run(UNIT, lambda: reading, ids, mock_sign).evidence.disposition == "PASS"
    assert ids == {UNIT.serial}
    assert electrical.run(UNIT, lambda: reading, ids, mock_sign).evidence.disposition == "FAIL"


@pytest.mark.parametrize("change", [
    {"aligned": False}, {"vlt_pct": 84.99}, {"haze_pct": 3.01}, {"q_red": .799},
    {"q_yellow": .599}, {"q_green": .599}, {"q_blue": .599},
    {"night_min_nits": 4.99}, {"night_max_nits": 15.01}, {"day_peak_nits": 1501},
    {"foveal_lit_pixels": 1}, {"dark_us": 15099}, {"dark_us": 15100},
    {"dark_us": 99}, {"timing_uncertainty_us": -1},
])
def test_eol2_reject(change: dict[str, Any]) -> None:
    result = optics.run(UNIT, lambda: replace(LIGHT, **change), mock_sign)
    assert result.evidence.disposition == "FAIL"


@pytest.mark.parametrize("change", [
    {"observed_yaw": .501}, {"observed_pitch": -.501}, {"survey_valid": False},
    {"keyed": False}, {"retained": False}, {"material": "unknown"}, {"vehicle": "unknown"},
    {"start_ghz": 76.99}, {"start_ghz": 77.01}, {"bandwidth_ghz": 4.01},
    {"average_rbw_mhz": 0.1}, {"peak_rbw_mhz": 2}, {"peak_integrated": True},
    {"average_integrated": False}, {"full_band_sweep": False},
    {"average_detector": "peak"}, {"peak_detector": "average"},
    {"average_dbm": 50.01}, {"peak_dbm": 55.01}, {"unwanted_dbm_mhz": -29.99},
    {"country": "other"}, {"dfs_enabled": True}, {"width_mhz": 40},
    {"center_mhz": 5260}, {"center_mhz": 5720}, {"center_mhz": 5915},
    {"center_mhz": 5925}, {"center_mhz": 6425}, {"center_mhz": 6435},
])
def test_eol3_reject(change: dict[str, Any]) -> None:
    assert rf.run(UNIT, lambda: replace(RF, **change), mock_sign).evidence.disposition == "FAIL"


def images(authority: TestAuthority) -> firmware.Reading:
    def image(role: str) -> firmware.Firmware:
        f = firmware.Firmware(role, "mock-C", "v2", 2, role.encode(), "")
        return replace(f, signature=authority.sign(f.identity()))
    return firmware.Reading(image("pod"), image("glasses"), 120, True)


def test_eol4_reject(keys: dict[str, TestAuthority]) -> None:
    issuer = keys["issuer"]
    pair = images(issuer)
    for invalid in (replace(pair.pod, image=b"tampered"), replace(pair.pod, signature=""),
                    replace(pair.pod, abi=1), replace(pair.pod, revision="other"),
                    replace(pair.pod, version="v1"), pair.glasses):
        def read_pod(f: firmware.Firmware = invalid) -> firmware.Reading:
            return replace(pair, pod=f)
        result = firmware.run(UNIT, read_pod, issuer.verify, mock_sign)
        assert result.evidence.disposition == "FAIL"
    for bad in (replace(pair, capture_to_light_ms=120.01), replace(pair, station_loopback_ok=False),
                replace(pair, glasses=replace(pair.glasses, signature=""))):
        def read_pair(b: firmware.Reading = bad) -> firmware.Reading:
            return b
        assert firmware.run(UNIT, read_pair, issuer.verify, mock_sign).evidence.disposition == "FAIL"


def test_batch_signed_coverage_and_tamper(keys: dict[str, TestAuthority]) -> None:
    trust = {s: keys[s].verify for s in STATIONS}
    pair = images(keys["issuer"])
    results = [
        electrical.run(UNIT, lambda: POWER, set(), keys["EOL-1"].sign),
        optics.run(UNIT, lambda: LIGHT, keys["EOL-2"].sign),
        rf.run(UNIT, lambda: RF, keys["EOL-3"].sign),
        firmware.run(UNIT, lambda: pair, keys["issuer"].verify, keys["EOL-4"].sign),
    ]
    bundle = assemble([UNIT], results, trust)[UNIT.serial]
    assert len(bundle.records) == 4 and len(bundle.bundle_digest) == 64
    assert all(x.evidence.evidence_type == MOCK for x in bundle.records)
    first = results[0]
    failed = electrical.run(UNIT, lambda: replace(POWER, active_w=1.0), set(),
                            keys["EOL-1"].sign)
    for invalid in (failed, replace(first, signature=""), replace(first, signature="00"*64),
                    replace(first, artifact="{}"), replace(first, station="EOL-2"),
                    replace(first, evidence=replace(first.evidence, reviewer="changed")),
                    replace(first, unit=replace(UNIT, firmware_version="older"))):
        with pytest.raises(ValueError):
            assemble([UNIT], [invalid, *results[1:]], trust)
    for i in range(4):
        with pytest.raises(ValueError):
            assemble([UNIT], results[:i] + results[i+1:], trust)
    other = replace(UNIT, serial="SIL-02", calibration_digest=digest({"reference": 2}))
    more = [
        electrical.run(other, lambda: replace(POWER, device_id=other.serial),
                       {UNIT.serial}, keys["EOL-1"].sign),
        optics.run(other, lambda: LIGHT, keys["EOL-2"].sign),
        rf.run(other, lambda: RF, keys["EOL-3"].sign),
        firmware.run(other, lambda: pair, keys["issuer"].verify, keys["EOL-4"].sign),
    ]
    batch_results = assemble([UNIT, other], [*more, *results], trust)
    assert set(batch_results) == {UNIT.serial, other.serial}
    assert batch_results[other.serial].bundle_digest != bundle.bundle_digest
    with pytest.raises(ValueError):
        assemble([other], [replace(r, unit=other) for r in results], trust)
    for batch in ([UNIT, other], [UNIT, UNIT], [other], []):
        with pytest.raises(ValueError):
            assemble(batch, results, trust)
    with pytest.raises(ValueError):
        assemble([UNIT], [*results, first], trust)
    with pytest.raises(ValueError):
        assemble([UNIT], results, {**trust, "EOL-1": keys["issuer"].verify})
    with pytest.raises(ValueError):
        replace(UNIT, calibration_digest="missing")
    with pytest.raises(ValueError):
        replace(UNIT, component_lots=())
