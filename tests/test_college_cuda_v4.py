import numpy as np
import pytest

from scripts.college_cuda_v4 import compare_raw


def test_parity_reports_absolute_error_and_preserves_query_order() -> None:
    scores = np.zeros((1, 300, 6), dtype=np.float32)
    boxes = np.zeros((1, 300, 4), dtype=np.float32)
    scores[0, 0, 0] = 1
    scores[0, 1, 0] = 2
    assert compare_raw([scores, boxes], [scores.copy(), boxes.copy()]) == 0
    shuffled = scores.copy()
    shuffled[:, [0, 1]] = shuffled[:, [1, 0]]
    assert compare_raw([scores, boxes], [shuffled, boxes]) == 1
    shifted = boxes.copy()
    shifted[0, 0, 0] = 1.5e-4
    assert compare_raw([scores, boxes], [scores, shifted]) > 1e-4
    shifted[0, 0, 0] = np.nan
    with pytest.raises(ValueError, match="finite FP32"):
        compare_raw([scores, boxes], [scores, shifted])
