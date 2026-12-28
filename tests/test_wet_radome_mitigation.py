import subprocess

import pytest

from mechanical.ansys.rf_hfss_openems.wet_radome_mitigation import droplets, loss_db
from protocol.hazard_packet import HazardPacket, Kind, State, Threat
from validation.hil.hil_replay_harness import bridge


def test_shedding() -> None:
    assert loss_db(1) == pytest.approx(22.779)
    assert loss_db(0) == pytest.approx(0.408)
    a, b, c = droplets(15, 110)
    x, y, z = droplets(30, 150)
    assert 0 < x < a < 1 and 1 < b < y and loss_db(0) < z < c < loss_db(1)
    assert droplets(30, 110)[1] < b
    with pytest.raises(ValueError):
        droplets(31, 110)


@pytest.mark.parametrize(
    ("snr", "flag", "state"),
    [
        ("20 18.01", "0", 0),
        ("20 18", "RADAR_WET_DEGRADED", 2),
        ("20 -2.779", "RADAR_WET_DEGRADED", 2),
        ("nan 10", "RADAR_REFERENCE_INVALID", 2),
        ("", "RADAR_REFERENCE_INVALID", 2),
    ],
)
def test_host(snr: str, flag: str, state: int) -> None:
    threat = Threat(Kind.FCW, 98, 800, 300, 1500, 2000)
    wire = HazardPacket(
        1, 100000, State.NOMINAL_FUSION, threats=(threat,), session_id=42, observed_us=100000
    ).encode()
    line = f"100000 42 3 0 1 1 0 60 38 38 100 {wire.hex()} {snr}\n"
    result = subprocess.run(
        [bridge(), "--snr"], input=line, capture_output=True, text=True, check=True
    )
    fields = result.stdout.split()
    assert fields[0] == str(state) and fields[6] == "1" and fields[-1] == flag
    if state == 2:
        assert fields[1:3] == ["0", "0"]
    assert "ROAD CLEAR" not in result.stdout
