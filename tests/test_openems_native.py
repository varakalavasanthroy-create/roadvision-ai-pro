from pathlib import Path

import numpy as np
import pytest

from mechanical.ansys.rf_hfss_openems.awr2944_asa_radome_openems import CFG, responses, transfer


@pytest.mark.parametrize("film", [0.0, 0.2, 0.5, 1.0])
def test_passive_stack_and_wet_film(film: float) -> None:
    for f in CFG["frequency_ghz"]:
        r, t = transfer(f, film)
        assert 0 < abs(r) ** 2 + abs(t) ** 2 < 1
        if film:
            assert abs(t) < abs(transfer(f, 0)[1])


def test_mesh_refinement_and_targets(tmp_path: Path) -> None:
    coarse = responses(tmp_path, False, 0.025)
    fine = responses(tmp_path, False, 0.0125)
    assert max(abs(fine[k] - v).max() for k, v in coarse.items()) < 0.25
    assert fine[0][0].max() > -10 and (-2 * fine[0][1]).max() > 1.5
    r, t = transfer(79, 0)
    assert np.allclose(fine[0][:, 2], 20 * np.log10(np.abs([r, t])), atol=0.02)
    assert 35.23 + fine[0][1].max() < 50
