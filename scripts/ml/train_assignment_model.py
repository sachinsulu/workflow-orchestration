"""Train a new, inactive assignment bundle. Existing versions are immutable."""
import argparse
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.preprocessing import LabelEncoder

from workflow.ml.artifacts import ROOT, PRIORITIES, assignment_inputs, load_assignment


def train(data, version, root=ROOT / "assignment"):
    if not re.fullmatch(r"v[1-9][0-9]*", version):
        raise ValueError("Use a numeric version such as v2")
    destination = root / version
    if destination.exists():
        raise FileExistsError(destination)
    numeric = data[["days_to_due", "workload", "was_on_time"]].to_numpy(dtype=float)
    if (not np.isfinite(numeric).all() or (numeric < 0).any()
            or (numeric != np.floor(numeric)).any() or set(numeric[:, 2]) != {0, 1}):
        raise ValueError("Expected nonnegative integer inputs and both binary outcome classes")
    encoder = LabelEncoder().fit(PRIORITIES)
    inputs = assignment_inputs(numeric[:, 0], numeric[:, 1], encoder.transform(data["priority"]))
    model = GradientBoostingClassifier(random_state=42).fit(inputs, numeric[:, 2].astype(int))

    root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=root) as tmp:
        stage = Path(tmp) / version
        stage.mkdir()
        joblib.dump(model, stage / "assignment_model.joblib")
        joblib.dump(encoder, stage / "assignment_priority_encoder.joblib")
        load_assignment(stage)
        stage.rename(destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv", type=Path)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    print("Validated inactive bundle", train(pd.read_csv(args.csv), args.version))
