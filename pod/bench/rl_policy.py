"""Optional advisory filter. Only the deterministic controller can authorize a threat."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from math import isfinite
from pathlib import Path
from threading import local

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

    # The tiny CPU network always consumes and returns fixed-shape float32.
    # Bind once per calling thread, keeping both arrays alive for the binding.
    # https://onnxruntime.ai/docs/api/python/api_summary.html#iobinding
    buffers = local()

    def propose(e: Evidence) -> bool:
        if not hasattr(buffers, "io"):
            x = np.empty((1, 5), dtype=np.float32)
            q = np.empty((1, 2), dtype=np.float32)
            io = session.io_binding()
            io.bind_cpu_input(inp.name, x)
            io.bind_output(out.name, "cpu", 0, np.float32, q.shape, q.ctypes.data)
            buffers.x, buffers.q, buffers.io = x, q, io
        buffers.x[0] = e.vector()
        session.run_with_iobinding(buffers.io)
        reject, retain = float(buffers.q[0, 0]), float(buffers.q[0, 1])
        if not isfinite(reject) or not isfinite(retain):
            raise ValueError("invalid policy result")
        return retain > reject

    return propose
