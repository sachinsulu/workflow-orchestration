from uuid import uuid4
from unittest.mock import patch

import pytest
from django.db import OperationalError
from django.urls import reverse

from accounts.models import CustomUser
from workflow.ml import inference
from workflow.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def candidate(client):
    admin = CustomUser.objects.create(
        username="manager", employee_id="M", is_first_login=False, is_superuser=True, is_staff=True,
    )
    client.force_login(admin)
    return CustomUser.objects.create(username="member", employee_id="B", is_first_login=False)


@pytest.mark.parametrize("admin", [False, True])
def test_create_failure_and_retry(client, candidate, admin, caplog):
    path = reverse("admin:workflow_task_add") if admin else "/tasks/create/"
    data = {"submission_key": uuid4(), "title": "Retry", "status": "todo"}
    with patch("workflow.services.scoring.predict_best_assignee", side_effect=ValueError("test error")):
        response = client.post(path, data, follow=True)
    assert b"Task changes were not saved" in response.content
    assert b"test error" not in response.content
    assert any(record.name == "workflow.services" and record.exc_info
               and "Scoring failed for task" in record.getMessage() for record in caplog.records)
    assert not Task.objects.exists()
    with patch("workflow.services.scoring.predict_task_priority", return_value="High"):
        assert client.post(path, data).status_code == 302
    task = Task.objects.get()
    assert task.assigned_to == candidate and task.priority == "High"
    assert not task.auto_assign_pending


@pytest.mark.parametrize("route", ["edit", "update", "row", "kanban", "admin"])
def test_failed_change_preserves_original(client, candidate, route):
    task = Task.objects.create(title="Original", status="in_progress", assigned_to=candidate)
    path = f"/tasks/{task.pk}/"
    if route == "admin":
        path = reverse("admin:workflow_task_change", args=[task.pk])
    else:
        path += {"edit": "edit/", "kanban": "status/htmx/"}.get(route, "update/")
    data = {"expected_revision": task.revision, "title": "New", "assigned_to": candidate.pk, "status": "done"}
    headers = {"HTTP_HX_REQUEST": "true"} if route in {"row", "kanban"} else {}
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError("offline")):
        response = client.post(path, data, **headers)
    assert response.status_code == {"row": 200}.get(route, 503)
    if route in {"row", "kanban"}:
        assert "X-Task-Saved" not in response and "X-Task-Status" not in response
        assert "Task changes were not saved" in response["X-Task-Error"]
    if route == "row":
        assert b"Task changes were not saved" in response.content
        assert b'value="in_progress" selected' in response.content
    task.refresh_from_db()
    assert task.title == "Original" and task.assigned_to == candidate
    assert task.status == "in_progress" and task.completed_at is None and task.was_on_time is None
    with patch("workflow.services.scoring.predict_task_priority", return_value="High"):
        response = client.post(path, data, **headers)
    task.refresh_from_db()
    assert task.status == "done" and task.completed_at and task.priority == "High"
    if route in {"row", "kanban"}:
        assert b"High" in response.content
        assert response["X-Task-Saved"] == str(task.pk)
        assert response["X-Task-Status"] == task.get_status_display() == "Done"
        assert "X-Task-Error" not in response


def test_batched_ranking_preserves_scores(candidate, django_assert_num_queries):
    users = [candidate] + [
        CustomUser.objects.create(username=f"candidate{i}", employee_id=str(i)) for i in range(1, 12)
    ]
    Task.objects.bulk_create([
        Task(title="Load", assigned_to=user, status="in_progress") for i, user in enumerate(users)
        for _ in range(i)
    ])
    Task.objects.create(title="Closed", assigned_to=candidate, status="done")
    expected = {
        user.username: inference.predict_best_assignee([user], 2, "High")[1][user.username]
        for user in users
    }
    model = inference.assignment_model
    with django_assert_num_queries(1), patch.object(model, "predict_proba", wraps=model.predict_proba) as predict:
        best, scores = inference.predict_best_assignee(users, 2, "High")
    predict.assert_called_once()
    assert scores == expected
    assert [result["current_workload"] for result in scores.values()] == list(range(12))
    assert best == candidate  # Lowest open workload, even when the model prefers a busier person.


@pytest.mark.parametrize("admin", [False, True])
def test_submission_retry_and_intentional_repeat(client, candidate, admin):
    path = reverse("admin:workflow_task_add") if admin else "/tasks/create/"
    data = {"submission_key": uuid4(), "title": "Same title", "status": "todo"}
    assert client.post(path, data).status_code == 302
    original = Task.objects.get()
    assert client.post(path, data).status_code == 302
    assert Task.objects.get().pk == original.pk
    assert client.post(path, {**data, "submission_key": uuid4()}).status_code == 302
    assert Task.objects.count() == 2


@pytest.mark.parametrize("route", ["create", "edit", "update", "row", "kanban", "admin"])
def test_locked_write_can_retry(client, candidate, route, caplog):
    task = Task.objects.create(title="Existing", assigned_to=candidate)
    base = f"/tasks/{task.pk}/"
    path = {"create": "/tasks/create/", "admin": reverse("admin:workflow_task_add"),
            "edit": base + "edit/", "kanban": base + "status/htmx/"}.get(route, base + "update/")
    data = {"expected_revision": task.revision, "submission_key": uuid4(), "title": "Retained", "status": "in_progress"}
    headers = {"HTTP_HX_REQUEST": "true"} if route in {"row", "kanban"} else {}
    with patch.object(Task, "save", side_effect=OperationalError("database is locked")):
        response = client.post(path, data, **headers)
    assert "SQLite lock during task" in caplog.text
    assert response.status_code == (200 if route == "row" else 503)
    if route == "kanban":
        assert "Database busy" in response["X-Task-Error"]
    else:
        assert b"Database busy" in response.content
    if route in {"create", "admin", "edit"}:
        assert b'value="Retained"' in response.content
    assert Task.objects.get().status == "todo"
    assert client.post(path, data, **headers).status_code == (200 if headers else 302)
    if route in {"admin", "create"}:
        task = Task.objects.get(submission_id=data["submission_key"])
        assert Task.objects.count() == 2
    task.refresh_from_db()
    assert task.status == ("todo" if route in {"admin", "create"} else "in_progress")
    assert task.completed_at is None


def test_unrelated_database_error_is_not_retryable(client, candidate):
    with patch.object(Task, "save", side_effect=OperationalError("disk I/O error")):
        with pytest.raises(OperationalError, match="disk I/O error"):
            client.post("/tasks/create/", {"title": "Test", "status": "todo", "submission_key": uuid4()})


def test_lock_during_scoring_rolls_back(client, candidate):
    data = {"title": "Test", "status": "todo", "submission_key": uuid4()}
    with patch("workflow.services.scoring.predict_best_assignee", side_effect=OperationalError("database is locked")):
        assert client.post("/tasks/create/", data).status_code == 503
    assert not Task.objects.exists()
    assert client.post("/tasks/create/", data).status_code == 302
    assert Task.objects.get().assigned_to == candidate


@pytest.mark.parametrize("suffix", ["update/", "status/htmx/"])
def test_unchanged_status_is_not_a_new_save(client, candidate, suffix):
    task = Task.objects.create(title="Already open", assigned_to=candidate)
    response = client.post(f"/tasks/{task.pk}/{suffix}", {"status": "todo"}, HTTP_HX_REQUEST="true")
    assert "X-Task-Saved" not in response
    assert response["X-Task-Unchanged"] == str(task.pk)
    assert response["X-Task-Status"] == "To Do"
    task.refresh_from_db()
    assert task.revision == 0
