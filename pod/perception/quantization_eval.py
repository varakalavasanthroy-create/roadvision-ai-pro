"""SIL / MOCKED VERIFICATION only. Supply percentages and elapsed concurrent ms."""
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite

from datasets.pipelines.ontology import CLASSES


@dataclass(frozen=True)
class Evaluation:
    failures: tuple[str, ...]
    evidence: str = "SIL / MOCKED VERIFICATION"
    hardware: str = "OPEN FOR STAGE 4.5 HARDWARE"


def evaluate(fp32_map: float, int8_map: float, recall: Mapping[str, tuple[float, float]],
             concurrent_ms: float, cpu_ops: set[str], approved_ops: set[str]) -> Evaluation:
    if set(recall) != set(CLASSES):
        raise ValueError("incomplete IN-1 recall")
    metrics = [fp32_map, int8_map, *(v for pair in recall.values() for v in pair)]
    if any(not isfinite(v) or not 0 <= v <= 100 for v in metrics):
        raise ValueError("invalid percentage")
    failures = []
    if fp32_map - int8_map > 1.0:
        failures.append("mAP")
    failures.extend(name for name, (fp, quant) in recall.items() if fp - quant > 2.0)
    if cpu_ops - approved_ops:
        failures.append("unbudgeted CPU")
    if not 0 < concurrent_ms <= 27:
        failures.append("concurrent latency")
    return Evaluation(tuple(failures))
