"""Offline configuration checks, never a regulatory approval."""

import json
from pathlib import Path
from typing import Any

from pod.power.automotive_transient_guard import IGN_SENSE
from scripts.hardware.validate_pinmux import load
from scripts.hardware.validate_radar_profiles import DIR, validate

ROOT = Path(__file__).resolve().parents[1]
OPEN = "PHYSICAL_GATE_OPEN"
PROFILES = ("highway_long_range_150m", "monsoon_wet_clutter", "urban_dense_2w")
SCOPES = {
    "radar": "G.S.R. 468(E) Rule 4(3) WPC ETA",
    "xr": "S.O. 1248(E) / 4997(E) Sl. 65 IS/IEC 62368-1:2023",
    "battery": "Sl. 20 IS 16046 (Part 2):2018",
    "installation": "CMVR removable, no permanent wiring, independent tether",
    "privacy": "DPDP Act 2023 G.S.R. 843(E) and Rules 2025 G.S.R. 846(E)",
    "road": "ARAI, driver trials and road release",
    "glasses": "Rx, thermal, optical, auditory and retention testing",
    "electronics": "PCB, transients, EMC and secure boot",
}


def verify(root: Path = DIR) -> dict[str, Any]:
    if {f.stem for f in root.glob("*.cfg")} != set(PROFILES):
        raise ValueError("unexpected or missing radar profile")
    profiles = []
    for name in PROFILES:
        path = root / (name + ".cfg")
        details = validate(path)
        profile = next(
            row.split() for row in path.read_text().splitlines() if row.startswith("profileCfg ")
        )
        start = float(profile[2])
        end = start + details["bandwidth_ghz"]
        if not 77 < start < end < 81 or end - start > 4 or details["physical"] != OPEN:
            raise ValueError("WPC configuration envelope")
        profiles.append(dict(name=name, start_ghz=start, end_ghz=end, sha256=details["sha256"]))
    if any(IGN_SENSE in pins for pins in load()["gpio"].values()):
        raise ValueError("ignition pin conflict")
    dossier = (ROOT / "docs/compliance/india_regulatory_dossier_2026.md").read_text(
        encoding="utf-8"
    )
    if any(
        s not in dossier
        for s in (
            "Sl. 65",
            "Sl. 20",
            "846(E)",
            "468(E)",
            "−30 dBm/MHz",
            "62368-1:2023",
            "72 hours",
            OPEN,
            "CMVR",
            "16046 (Part 2):2018",
        )
    ):
        raise ValueError("missing dossier coverage")
    return dict(
        physical=OPEN,
        release_allowed=False,
        profiles=profiles,
        measurements_required=dict(
            average_eirp_dbm=50, peak_eirp_dbm=55, unwanted_dbm_per_mhz=-30, rbw_mhz=1
        ),
        gates={k: dict(authority=v, status=OPEN) for k, v in SCOPES.items()},
    )


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
