"""Create reproducible synthetic data for experiments only."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from workflow.ml.artifacts import PRIORITIES
from workflow.ml.evaluation import legacy_penalty


def synthetic_data(seed, size=3000):
    rng = np.random.default_rng(seed)
    band = rng.choice(4, size=size, p=[7/30, 8/30, 9/30, 6/30])
    days = rng.integers(np.take([0, 3, 7, 30], band), np.take([3, 7, 30, 180], band))
    load = rng.integers(0, 12, size)
    priority = rng.choice(PRIORITIES, size)
    rate = 0.85 * legacy_penalty(load) * np.where(days <= 2, 0.75, 1) * np.where(priority == "High", 0.85, 1)
    return pd.DataFrame({
        "days_to_due": days, "workload": load, "priority": priority,
        "was_on_time": (rng.random(size) < rate).astype(int),
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    synthetic_data(args.seed).to_csv(args.output, index=False, mode="x")
