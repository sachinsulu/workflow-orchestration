"""Shared contracts for trusted, versioned scikit-learn artifacts."""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent / "ml_models"
ASSIGNMENT_VERSION = "v1"
PRIORITY_VERSION = "v1"
PRIORITIES = ("High", "Low", "Medium")
STATUSES = ("done", "in_progress", "todo")
FEATURES = ("days_to_due", "workload", "priority_enc")
PRIORITY_FEATURES = ("days_to_due", "pending_tasks", "status_enc")


def assignment_inputs(days, workloads, encoded_priority):
    return pd.DataFrame(dict(zip(FEATURES, (days, workloads, encoded_priority))))


def probabilities(model, inputs):
    output = np.asarray(model.predict_proba(inputs))
    if (output.shape != (len(inputs), 2) or not np.isfinite(output).all()
            or (output < 0).any() or (output > 1).any() or not np.allclose(output.sum(axis=1), 1)):
        raise ValueError("Invalid assignment probabilities")
    return output[:, 1]


def load_assignment(directory):
    model = joblib.load(directory / "assignment_model.joblib")
    encoder = joblib.load(directory / "assignment_priority_encoder.joblib")
    if (tuple(model.feature_names_in_) != FEATURES or tuple(model.classes_) != (0, 1)
            or tuple(encoder.classes_) != PRIORITIES):
        raise ValueError("Incompatible assignment model or priority encoder")
    probabilities(model, assignment_inputs([0, 2, 30], [0, 5, 10], encoder.transform(PRIORITIES)))
    return model, encoder


def load_priority(directory):
    model = joblib.load(directory / "task_priority_model.joblib")
    status = joblib.load(directory / "status_encoder.joblib")
    priority = joblib.load(directory / "priority_encoder.joblib")
    if (tuple(model.feature_names_in_) != PRIORITY_FEATURES or tuple(status.classes_) != STATUSES
            or tuple(priority.classes_) != PRIORITIES):
        raise ValueError("Incompatible priority model or encoders")
    predict_priority(model, status, priority, "todo", 2, 0)
    return model, status, priority


def predict_priority(model, status_encoder, priority_encoder, status, days, pending):
    inputs = pd.DataFrame([[days, pending, status_encoder.transform([status])[0]]], columns=PRIORITY_FEATURES)
    return str(priority_encoder.inverse_transform(model.predict(inputs))[0])
