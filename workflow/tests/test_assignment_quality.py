from datetime import timedelta
from io import StringIO
from unittest.mock import patch

import joblib
import pytest
from django.core.management import call_command
from django.utils import timezone

from accounts.models import CustomUser
from scripts.ml.generate_assignment_data import synthetic_data
from scripts.ml.train_assignment_model import train
from workflow.ml import artifacts, inference
from workflow.models import AssignmentObservation, Task
from workflow.services import TaskProcessingError, save_and_score


@pytest.fixture
def users(db):
    return [CustomUser.objects.create(username=f"candidate{i}", employee_id=str(i), is_first_login=False) for i in range(2)]


def create_task(days=2):
    due = None if days is None else timezone.localdate() + timedelta(days=days)
    task = Task(title="Quality test", due_date=due)
    save_and_score(task)
    return task


def report():
    output = StringIO()
    call_command("assignment_report", stdout=output)
    return output.getvalue()


@pytest.mark.parametrize("close_each", [True, False])
def test_balanced_assignment_rotates_ties(users, close_each):
    assigned = []
    for _ in range(10):
        task = create_task()
        assigned.append(task.assigned_to)
        if close_each:
            task.status = "in_progress"
            save_and_score(task, fields={"status"})
            task.status = "done"
            save_and_score(task, fields={"status"})
    assert assigned == users * 5


def test_missing_date_is_not_training_evidence(users):
    with patch.object(inference.assignment_model, "predict_proba") as estimate:
        task = create_task(None)
    estimate.assert_not_called()
    assert task.priority == "Medium" and task.assigned_to == users[0]
    assert not AssignmentObservation.objects.exists()


@pytest.mark.parametrize("field", ["assigned_to", "due_date"])
def test_observation_tracks_only_attributable_outcomes(users, field, client):
    task = create_task()
    record = AssignmentObservation.objects.get()
    assert record.task == task and record.days_to_due == 2 and record.workload == 0
    assert 0 <= record.probability <= 1
    assert "completed: 0" in report()
    Task.objects.create(assigned_to=task.assigned_to, title="More work")
    task.status = "in_progress"
    save_and_score(task, fields={"status"})
    task.status = "done"
    save_and_score(task, fields={"status"})
    record.refresh_from_db()
    assert task.workload == 1 and record.workload == 0
    assert "n=1 raw Brier" in report()
    root = CustomUser.objects.create(username="root", employee_id="r", is_superuser=True, is_first_login=False)
    client.force_login(root)
    client.post(f"/tasks/{task.pk}/update/", {"status": "todo", "expected_revision": task.revision})
    task.refresh_from_db()
    assert "completed: 0" in report()
    setattr(task, field, users[1] if field == "assigned_to" else timezone.localdate())
    save_and_score(task, fields={field})
    assert not AssignmentObservation.objects.exists()


def test_missing_bundle_and_fallback(users, tmp_path, client):
    with patch.object(artifacts, "ROOT", tmp_path):
        assert inference._load(artifacts.load_assignment, "assignment", "v1") is None
        assert inference._load(artifacts.load_priority, "priority", "v1") is None
    admin = CustomUser.objects.create(username="owner", employee_id="root", is_superuser=True, is_first_login=False)
    client.force_login(admin)
    Task.objects.create(title="Busy", assigned_to=users[0])
    with patch.object(inference, "ASSIGNMENT_ML_AVAILABLE", False), patch.object(inference, "ML_AVAILABLE", False):
        task = create_task()
        assert task.assigned_to == users[1] and task.priority == "Medium"
        response = client.get("/manager-dashboard/")
        assert b"Priority model unavailable" in response.content
        assert b"Assignment predictions unavailable" in response.content
    assert not AssignmentObservation.objects.exists()


def test_optional_estimation_failure_keeps_balancing(users, caplog):
    with patch.object(inference.assignment_model, "predict_proba", side_effect=RuntimeError("private detail")):
        task = create_task()
    assert task.assigned_to == users[0]
    assert not AssignmentObservation.objects.exists()
    assert "private detail" not in caplog.text and "candidate0" not in caplog.text
    assert inference.model_warnings()
    create_task()
    assert not inference.model_warnings()


def test_priority_prediction_failure_rolls_back(users):
    with patch.object(inference.priority_bundle[0], "predict", side_effect=ValueError("bad result")):
        with pytest.raises(TaskProcessingError):
            create_task()
    assert not Task.objects.exists() and inference.model_warnings()
    create_task()
    assert not inference.model_warnings()


def test_training_versions_are_validated_and_immutable(tmp_path):
    data = synthetic_data(5, 160)
    bundle = train(data, "v2", tmp_path)
    model, encoder = artifacts.load_assignment(bundle)
    assert tuple(model.feature_names_in_) == artifacts.FEATURES
    assert tuple(encoder.classes_) == artifacts.PRIORITIES
    with pytest.raises(FileExistsError):
        train(data, "v2", tmp_path)
    with patch("scripts.ml.train_assignment_model.load_assignment", side_effect=ValueError("bad model")):
        with pytest.raises(ValueError):
            train(data, "v3", tmp_path)
    assert not (tmp_path / "v3").exists()
    encoder.classes_ = encoder.classes_[::-1]
    joblib.dump(encoder, bundle / "assignment_priority_encoder.joblib")
    with pytest.raises(ValueError, match="Incompatible"):
        artifacts.load_assignment(bundle)


def test_reject_invalid_probability():
    with patch.object(inference.assignment_model, "predict_proba", return_value=[[0, float("nan")]]):
        with pytest.raises(ValueError):
            artifacts.probabilities(inference.assignment_model, [1])
