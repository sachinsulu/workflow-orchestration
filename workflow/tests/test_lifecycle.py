from datetime import date, datetime, timedelta, timezone as tz
from unittest.mock import patch

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from workflow.forms import TaskForm
from workflow.models import Task
from workflow.services import assign_task_and_set_priority, recalculate_task_priority
from workflow.tasks import assign_and_score_task_async

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(client):
    user = CustomUser.objects.create(username="manager", employee_id="M", is_first_login=False)
    user.groups.add(Group.objects.create(name="Manager"))
    client.force_login(user)
    return user


@pytest.fixture
def member():
    return CustomUser.objects.create(username="member", employee_id="B", is_first_login=False)


@pytest.mark.parametrize("route", ["edit", "update", "row", "kanban", "admin"])
def test_completion_lifecycle(client, manager, route):
    task = Task.objects.create(title="Lifecycle", assigned_to=manager)
    path = f"/tasks/{task.pk}/"
    data = {"title": task.title, "assigned_to": manager.pk}
    headers = {}
    if route == "admin":
        manager.is_superuser = manager.is_staff = True
        manager.save()
        path = reverse("admin:workflow_task_change", args=[task.pk])
    elif route == "kanban":
        path += "status/htmx/"
    elif route == "edit":
        path += "edit/"
    else:
        path += "update/"
        if route == "row":
            headers["HTTP_HX_REQUEST"] = "true"

    with patch("workflow.views.recalculate_task_priority_async.delay") as enqueue:
        for status in ["done", "done", "in_progress", "done"]:
            previous = task.completed_at
            response = client.post(path, {**data, "status": status}, **headers)
            assert response.status_code == (200 if route in ("row", "kanban") else 302)
            task.refresh_from_db()
            assert task.status == status
            if status == "done":
                assert task.completed_at and task.was_on_time is True
                if previous:
                    assert task.completed_at == previous
            else:
                assert task.completed_at is None and task.was_on_time is None
        if route != "admin":
            enqueue.assert_called_with(task.pk)


@pytest.mark.parametrize("second,on_time", [(0, False), (-1, True)])
def test_kathmandu_midnight(second, on_time):
    midnight = datetime(2026, 1, 1, 18, 15, tzinfo=tz.utc)
    with patch("django.utils.timezone.now", return_value=midnight + timedelta(seconds=second)):
        task = Task.objects.create(title="Boundary", status="done", due_date=date(2026, 1, 1))
        assert task.was_on_time is on_time
        with patch("workflow.services.predict_task_priority", return_value="Low") as predict:
            task.due_date = date(2026, 1, 3)
            task.save()
            recalculate_task_priority(task)
            assert predict.call_args.kwargs["days_to_due"] == (2 if on_time else 1)


def test_manual_assignment_and_reassignment(client, manager, member):
    data = {"title": "Manual", "status": "done", "assigned_to": member.pk}
    with patch("workflow.views.assign_and_score_task_async.delay") as auto, \
            patch("workflow.views.recalculate_task_priority_async.delay") as score:
        assert client.post("/tasks/create/", data).status_code == 302
        task = Task.objects.get()
        assert task.completed_at and task.assigned_to == member
        auto.assert_not_called()
        score.assert_called_once_with(task.pk)
        url = f"/tasks/{task.pk}/edit/"
        client.post(url, {**data, "assigned_to": manager.pk})
        task.refresh_from_db()
        assert task.assigned_to == manager
        member.is_active = False
        member.save()
        assert client.post(url, data).status_code == 200
        task.refresh_from_db()
        assert task.assigned_to == manager
        client.post(url, {**data, "assigned_to": ""})
        task.refresh_from_db()
        assert task.assigned_to is None and task.workload == 0
        assert assign_and_score_task_async.run(task.pk) is False
        task.refresh_from_db()
        assert task.assigned_to is None


def test_no_candidates_and_manual_recovery(client):
    root = CustomUser.objects.create(username="root", employee_id="R", is_superuser=True, is_first_login=False)
    client.force_login(root)
    with patch("workflow.views.assign_and_score_task_async.delay") as auto:
        client.post("/tasks/create/", {"title": "Pending", "status": "todo"})
    task = Task.objects.get()
    auto.assert_called_once_with(task.pk)
    assert assign_and_score_task_async.run(task.pk) is False
    Task.objects.create(title="Other")
    recalculate_task_priority(task)
    assert task.workload == 0
    for path in ["/tasks/", "/kanban/", f"/tasks/{task.pk}/"]:
        assert b"Unassigned" in client.get(path).content
    candidate = CustomUser.objects.create(username="new", employee_id="N")
    with patch("workflow.views.recalculate_task_priority_async.delay"):
        client.post(f"/tasks/{task.pk}/edit/", {
            "title": task.title, "status": "todo", "assigned_to": candidate.pk,
        })
    task.refresh_from_db()
    assert task.assigned_to == candidate


def test_duplicate_assignment_and_refresh(member):
    task = Task.objects.create(title="Auto")
    assign_task_and_set_priority(task)
    assert task.assigned_to == member and task.workload == 0
    with patch("workflow.services.predict_best_assignee") as rank:
        assign_task_and_set_priority(task)
        rank.assert_not_called()
    assert task.workload == 0
    other = Task.objects.create(title="Other", assigned_to=member)
    with patch("workflow.services.predict_task_priority", return_value="Medium") as predict:
        call_command("refresh_priorities")
        assert predict.call_args.kwargs["days_to_due"] == 999
    task.refresh_from_db()
    assert task.workload == 1
    other.status = "done"
    other.save()
    call_command("refresh_priorities")
    task.refresh_from_db()
    assert task.workload == 0


def test_stale_score_cannot_overwrite_edits(member):
    task = Task.objects.create(title="Old")
    Task.objects.filter(pk=task.pk).update(title="Edited", assigned_to=member)

    def predict(**kwargs):
        if kwargs["status"] == "todo":
            Task.objects.filter(pk=task.pk).update(status="in_progress")
            return "Low"
        return "High"

    with patch("workflow.services.predict_task_priority", side_effect=predict):
        recalculate_task_priority(task)
    task.refresh_from_db()
    assert (task.title, task.assigned_to, task.status, task.priority) == (
        "Edited", member, "in_progress", "High",
    )


def test_overdue_edit():
    yesterday = timezone.localdate() - timedelta(days=1)
    task = Task.objects.create(title="Old", due_date=yesterday)
    data = {"title": "New", "status": "todo", "due_date": yesterday}
    form = TaskForm(data, instance=task)
    assert form.is_valid()
    assert form.fields["due_date"].widget.attrs.get("min", "") <= yesterday.isoformat()
    assert not TaskForm({**data, "due_date": yesterday - timedelta(days=1)}, instance=task).is_valid()
    assert not TaskForm(data).is_valid()


def test_assignment_race_preserves_manual_choice(manager, member):
    task = Task.objects.create(title="Race")

    def choose(**kwargs):
        manual = Task.objects.get(pk=task.pk)
        manual.assigned_to = member
        manual.save(update_fields=["assigned_to"])
        return manager, {}

    with patch("workflow.services.predict_best_assignee", side_effect=choose):
        assign_task_and_set_priority(task)
    task.refresh_from_db()
    assert task.assigned_to == member and not task.auto_assign_pending


def test_workload_changed_during_prediction(member):
    task = Task.objects.create(title="Snapshot", assigned_to=member)

    def predict(**kwargs):
        if not kwargs["pending_tasks"]:
            Task.objects.create(title="Concurrent", assigned_to=member)
            return "Low"
        return "High"

    with patch("workflow.services.predict_task_priority", side_effect=predict):
        recalculate_task_priority(task)
    assert (task.workload, task.priority) == (1, "High")


def test_model_fallbacks(member):
    task = Task.objects.create(title="Fallback")
    with patch("workflow.ml_utils.ML_AVAILABLE", False), patch("workflow.ml_utils.ASSIGNMENT_ML_AVAILABLE", False):
        assert assign_task_and_set_priority(task)
    assert task.assigned_to == member and task.priority == "Medium"


def test_admin_create_and_reassign(client, manager, member, django_capture_on_commit_callbacks):
    manager.is_superuser = manager.is_staff = True
    manager.save()
    data = {"title": "Admin task", "assigned_to": member.pk, "status": "done"}
    with patch("workflow.admin.recalculate_task_priority_async.delay") as score:
        with django_capture_on_commit_callbacks(execute=True):
            assert client.post(reverse("admin:workflow_task_add"), data).status_code == 302
        task = Task.objects.get()
        score.assert_called_once_with(task.pk)
        assert task.assigned_to == member and task.completed_at
        completed = task.completed_at
        url = reverse("admin:workflow_task_change", args=[task.pk])
        invalid = client.post(url, {**data, "assigned_to": manager.pk})
        assert "assigned_to" in invalid.context["adminform"].form.errors
        other = CustomUser.objects.create(username="other", employee_id="O")
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post(url, {**data, "assigned_to": other.pk})
            assert response.status_code == 302
        task.refresh_from_db()
        assert task.assigned_to == other and task.completed_at == completed
