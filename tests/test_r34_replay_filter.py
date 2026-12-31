"""Local replay calibration is independent of the release registry and hardware path."""

import numpy as np
import pytest

from pod.bench.r34_replay import decode_replay, rescore


def test_supported_walker_and_ambiguous_box() -> None:
    logits = np.full((1, 300, 6), -8.0, np.float32)
    boxes = np.zeros((1, 300, 4), np.float32)
    boxes[0, :3] = [0.5, 0.5, 0.06, 0.25]
    boxes[0, 3] = [0.3, 0.5, 0.25, 0.06]
    logits[0, 0, 2] = logits[0, 3, 2] = -0.4
    before = logits.copy()
    out = rescore(logits, boxes)
    assert out[0, 0, 2] > -1.09 and out[0, 3, 2] < -1.1
    assert np.all(out <= logits)
    np.testing.assert_array_equal(logits, before)
    np.testing.assert_array_equal(out[:, :, [0, 1, 3, 4, 5]], logits[:, :, [0, 1, 3, 4, 5]])
    assert [r.label for r in decode_replay([logits, boxes])] == ["pedestrian"]


def test_sparse_and_crowded_queries() -> None:
    logits = np.full((1, 300, 6), -9.0, np.float32)
    boxes = np.zeros((1, 300, 4), np.float32)
    for i in range(5):
        boxes[0, i * 3 : i * 3 + 3] = [0.1 + i * 0.17, 0.45, 0.045, 0.2]
    logits[0, 0, 2] = 2.0
    logits[0, 3, 2] = -0.5
    assert len(decode_replay([logits, boxes])) == 1
    logits[0, :15:3, 2] = 1.5
    assert len(decode_replay([logits, boxes])) == 5
    logits[0, 1, 2] = 1.45
    assert len(decode_replay([logits, boxes])) == 5
    logits.fill(-20)
    assert decode_replay([logits, boxes]) == []


@pytest.mark.parametrize("bad", [np.nan, np.inf, -1.0, 1.1])
def test_invalid_coordinates(bad: float) -> None:
    logits = np.zeros((1, 300, 6), np.float32)
    boxes = np.full((1, 300, 4), bad, np.float32)
    with pytest.raises(ValueError):
        rescore(logits, boxes)
