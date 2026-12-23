"""Offline diagnostics. Nothing here selects an assignee."""
import numpy as np


def legacy_penalty(workload):
    load = np.asarray(workload)
    return np.where(load >= 10, 0.4, 1 - np.maximum(load - 5, 0) * 0.08)


def compare_penalty(outcomes, probabilities, workloads):
    """Mean squared errors on the same cases, lower is better."""
    actual = np.asarray(outcomes, dtype=float)
    raw = np.asarray(probabilities, dtype=float)
    penalized = raw * legacy_penalty(workloads)
    return float(np.mean((actual - raw) ** 2)), float(np.mean((actual - penalized) ** 2))
