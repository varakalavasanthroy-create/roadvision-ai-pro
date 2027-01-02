"""Guard Run 10E provenance, current CAD ownership and fail-closed acceptance."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from mechanical.ansys.run10e.audit import audit_entry
from mechanical.ansys.run10e.common import PHYSICAL
from mechanical.ansys.run10e.dynamics import psd_profile
from mechanical.ansys.run10e.full_screening import material
from validation.virtual_lab.test_release_acceptance import (
    BASE,
    REPORTS,
    report,
    require_hash,
    require_native,
    validate_mapdl_attestation,
    validate_mapdl_execution,
)


def test_active_gate_uses_spaceclaim_and_preserves_hfss() -> None:
    assert set(REPORTS) == {"spaceclaim", "fluent", "mapdl", "hfss"}
    assert "spaceclaim" in REPORTS["spaceclaim"]
    assert report("hfss")["status"] == "BLOCKED_SOLVER_UNAVAILABLE"
    assert report("hfss")["native_samples_count"] == 0


def test_committed_cad_exports_match_native_attestation() -> None:
    data = report("spaceclaim")
    for name, expected in data["artifacts_sha256"].items():
        require_hash((BASE / REPORTS["spaceclaim"]).parent / name, expected)
    for name in ("glasses", "pod"):
        step = (BASE / REPORTS["spaceclaim"]).with_name(f"run10e_{name}.step")
        assert 0 < step.stat().st_size < 10_000_000
        assert step.read_bytes().startswith(b"ISO-10303-21;")


@pytest.mark.parametrize("name", ["fluent", "mapdl", "hfss"])
def test_incomplete_evidence_cannot_enter_release(name: str) -> None:
    data = report(name)
    if data["status"] != "NATIVE_SOLVER_PASS" or data["requirements_status"] != "PASS":
        with pytest.raises(AssertionError):
            require_native(data)


def test_all_current_physical_gates_stay_open() -> None:
    assert set(PHYSICAL.values()) == {"PHYSICAL_GATE_OPEN"}
    for name in ("spaceclaim", "fluent", "mapdl"):
        gates = report(name)["physical_gates"]
        assert set(PHYSICAL) <= set(gates)
        assert set(gates.values()) == {"PHYSICAL_GATE_OPEN"}


def test_sha256_detects_artifact_tampering(tmp_path: Path) -> None:
    artifact = tmp_path / "export.txt"
    artifact.write_bytes(b"original artifact bytes")
    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    require_hash(artifact, digest)
    artifact.write_bytes(b"changed artifact bytes")
    with pytest.raises(AssertionError, match="SHA-256 mismatch"):
        require_hash(artifact, digest)


def test_standard_reference_does_not_fabricate_2000hz_psd() -> None:
    baseline = json.loads((BASE / "mechanical/ansys/run10e/baselines.json").read_text())
    structural = baseline["structural"]
    assert structural["requested_random_band_hz"] == [10, 2000]
    assert structural["standard_psd_frequency_hz"][-1] == 1000
    assert structural["edition_and_extended_psd_acceptance"] == "OPEN_INPUT_QUALIFICATION"
    assert structural["shock_peak_g"] == 50 and structural["shock_duration_s"] == .011
    assert baseline["pod"]["total_heat_w"] == sum(baseline["pod"]["heat_sources_w"].values()) == 9.5


def test_full_geometry_screening_attestation_keeps_acceptance_open() -> None:
    data = report("mapdl")
    validate_mapdl_attestation(data)
    assert data["requirements_status"] == "OPEN_MODEL_SCOPE"
    assert data["full_scope_gate"] == "BLOCKED_MISSING_INPUT"
    assert data["factor_of_safety_min"] is None and data["solder_life_claim"] is False
    assert data["bga_stackup_solder_and_psd_qualified"] is False
    assert data["no_permanent_deformation_verified"] is False
    assert data["legacy_diagnostic"]["factor_of_safety_min"] < 2
    assert (data["status"] == "NATIVE_SOLVER_PASS") == data["psd_covariance_valid"]


@pytest.mark.release_gate
def test_full_geometry_screening_matches_local_native_artifacts() -> None:
    validate_mapdl_execution(report("mapdl"))


def test_screening_does_not_close_missing_qualification_inputs() -> None:
    data = json.loads((BASE / "mechanical/ansys/run10e/screening_inputs.json").read_text())
    psd = data["random_vibration"]
    assert psd["frequency_hz"] == [10, 400, 1000] and psd["psd_m2_s4_per_hz"] == [30, .2, .2]
    assert psd["axes"] == ["X", "Y", "Z"] and psd["modal_damping_ratio"] == .02
    assert psd["extension_above_1000_hz"] == "BLOCKED_MISSING_INPUT"
    assert data["shock"]["peak_g"] == 30 and data["shock"]["duration_s"] == .011
    assert data["pcb"]["exact_altium_stackup_and_solder_fatigue_acceptance"] == "BLOCKED_MISSING_INPUT"
    assert data["pcb"]["device_operating_tj_max_c"] == 140


def test_camera_seal_cannot_receive_metal_barrel_yield_allowable() -> None:
    seal = material("CAMERA_BARREL_TO_HOUSING_SEAL")
    barrel = material("RECESSED_HDR_CAMERA_BARREL")
    assert seal[0] <= 1e7 and seal[3] is None
    assert barrel[0] >= 1e10 and barrel[3] is not None


def test_psd_refinement_preserves_approved_anchors_and_band() -> None:
    profile = psd_profile()
    frequency, values = profile["frequency_hz"], profile["psd_m2_s4_per_hz"]
    assert min(frequency) == 10 and max(frequency) == 1000
    assert [values[frequency.index(f)] for f in (10, 400, 1000)] == [30, .2, .2]
    assert all(.1 < a/b < 10 for a, b in zip(values, values[1:], strict=False))


def test_unconverged_pod_temperatures_cannot_be_promoted() -> None:
    data = report("fluent")
    pod = data["pod_screening"]
    assert pod["solver_iterations_completed"] is True and pod["software_version"] == "26.1.0"
    assert pod["design_acceptance"] is pod["junction_to_case_models_qualified"] is False
    assert data["full_pod_55c_thermal_verified"] is False
    assert data["tilted_pod_120kmh_aerodynamics_verified"] is False
    if pod["last_residuals"]["continuity"] >= 1e-4 or pod["energy_imbalance_fraction"] >= .01:
        assert pod["design_acceptance"] is False


@pytest.mark.parametrize("path,size", [
    ("docs/SRS_ARCHITECTURE_C.md", 100),
    ("mechanical/ansys/rf_hfss_openems/outputs/openems_wet.json", 100),
    ("mechanical/ansys/run10e/outputs/test.cas.h5", 100),
    ("mechanical/ansys/run10e/outputs/test.dat.gz", 100),
    ("mechanical/ansys/run10e/outputs/test.rst", 100),
    ("mechanical/ansys/run10e/outputs/test.rdsp", 100),
    ("mechanical/ansys/run10e/outputs/test.mode", 100),
    ("mechanical/ansys/run10e/outputs/test.db", 100),
    ("mechanical/ansys/run10e/outputs/test.msh.h5", 100),
    ("mechanical/ansys/run10e/model.aedtresults/report.json", 100),
    ("mechanical/cad/spaceclaim/outputs/part.scdocx", 100),
    ("mechanical/cad/spaceclaim/outputs/part.step", 10_000_000),
    ("mechanical/ansys/run10e/outputs/huge.json", 50_000_001),
])
def test_run10e_staging_rejects_unowned_or_heavy_files(path: str, size: int) -> None:
    assert audit_entry(path, size)


def test_run10e_staging_allows_compact_owned_artifacts() -> None:
    assert not audit_entry(REPORTS["spaceclaim"], 5000)
    assert not audit_entry("mechanical/cad/spaceclaim/outputs/part.step", 9_999_999)
