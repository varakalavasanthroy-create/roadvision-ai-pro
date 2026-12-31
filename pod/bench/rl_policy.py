"""Optional advisory filter. Only the deterministic controller can authorize a threat."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from math import isfinite
from pathlib import Path

import numpy as np

from pod.bench.edge import checked
from protocol.hazard_packet import Kind


@dataclass(frozen=True)
class Evidence:
    confidence: float
    glare: bool
    radar_confirmed: bool
    mapped: bool
    ticks: int = 3

    def vector(self) -> tuple[float, ...]:
        if not isfinite(self.confidence) or not 0 <= self.confidence <= 1:
            raise ValueError("bad advisory confidence")
        return (
            self.confidence,
            float(self.glare),
            float(self.radar_confirmed),
            float(self.mapped),
            min(3, self.ticks) / 3,
        )


Proposal = Callable[[Evidence], bool]


def shield(kind: Kind, *, eligible: bool, evidence: Evidence, policy: Proposal | None) -> bool:
    """A veto is final. Never consult a learned function for an FCW."""
    if not eligible or not evidence.radar_confirmed:
        return False
    if kind != Kind.POTHOLE or policy is None:
        return True
    try:
        return policy(evidence) is True
    except Exception:
        # Failure of this optional filter must not withdraw a concurrent FCW.
        return True


def load(path: Path, sha256: str) -> Proposal:
    ort = import_module("onnxruntime")
    if path.stat().st_size >= 100_000:
        raise ValueError("advisory policy size")
    options = ort.SessionOptions()
    options.intra_op_num_threads = options.inter_op_num_threads = 1
    session = ort.InferenceSession(
        checked(path, sha256), sess_options=options, providers=["CPUExecutionProvider"]
    )
    (inp,) = session.get_inputs()
    (out,) = session.get_outputs()
    if (
        inp.shape != [1, 5]
        or out.shape != [1, 2]
        or inp.type != out.type
        or inp.type != "tensor(float)"
    ):
        raise ValueError("wrong policy contract")

    def propose(e: Evidence) -> bool:
        (q,) = session.run([out.name], {inp.name: np.asarray([e.vector()], dtype=np.float32)})
        if not np.isfinite(q).all():
            raise ValueError("invalid policy result")
        return bool(q[0, 1] > q[0, 0])

    return propose
