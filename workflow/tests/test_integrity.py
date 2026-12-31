from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import OperationalError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.forms import UserProfileForm
from accounts.models import CustomUser
from workflow.models import AssignmentObservation, Comment, DeletedSubmission, Task
from workflow.services import TaskConflict, save_and_score

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(client):
    user = CustomUser.objects.create(username="manager", employee_id="M", is_first_login=False)
    user.groups.add(Group.objects.create(name="Manager"))
    client.force_login(user)
    return user


@pytest.fixture
def member():
    return CustomUser.objects.create(username="member", employee_id="U", is_first_login=False)


def edit_data(task, **extra):
    return {
        "title": task.title, "status": task.status,
        "assigned_to": task.assigned_to_id or "", "due_date": task.due_date or "",
        "expected_revision": task.revision, **extra,
    }


@pytest.mark.parametrize("admin", [False, True])
def test_two_sessions_keep_completion_and_submitted_title(client, manager, member, admin):
    task = Task.objects.create(title="Draft", status="in_progress", due_date=timezone.localdate(), assigned_to=member)
    path = f"/tasks/{task.pk}/edit/"
    if admin:
        manager.is_superuser = manager.is_staff = True
        manager.save()
        path = reverse("admin:workflow_task_change", args=[task.pk])
    assert b'name="expected_revision"' in client.get(path).content
    data = edit_data(task, title="My unsaved title")
    actor = Client()
    actor.force_login(member)
    assert actor.post(f"/tasks/{task.pk}/update/", {"status": "done", "expected_revision": 0}).status_code == 302
    task.refresh_from_db()
    stamp = task.completed_at
    result = client.post(path, data)
    assert b"Task changed" in result.content and b"My unsaved title" in result.content
    task.refresh_from_db()
    assert task.status == "done" and task.completed_at == stamp and task.was_on_time
    assert task.title == "Draft" and task.revision == 1


@pytest.mark.parametrize("field", ["assigned_to", "due_date"])
def test_after_validation_race(field, manager, member):
    task = Task.objects.create(title="Original", assigned_to=member)
    stale = Task.objects.get(pk=task.pk)
    setattr(task, field, manager if field == "assigned_to" else timezone.localdate())
    save_and_score(task, fields={field})
    stale.title = "Old write"
    with pytest.raises(TaskConflict):
        save_and_score(stale, fields={"title"})
    stale.refresh_from_db()
    assert stale.title == "Original" and getattr(stale, field) == getattr(task, field)


def test_duplicate_completion_uses_first_timestamp(member):
    task = Task.objects.create(title="First", status="in_progress", assigned_to=member)
    second = Task.objects.get(pk=task.pk)
    task.status = second.status = "done"
    save_and_score(task, fields={"status"})
    save_and_score(second, fields={"status"})
    assert second.completed_at == task.completed_at and second.revision == task.revision == 1


@pytest.mark.parametrize("days", [-1, 0, None])
def test_deadline_requires_reopening(days, manager, member, client):
    today = timezone.localdate()
    due = today + timedelta(days=days) if days is not None else None
    task = Task.objects.create(title="Deadline", assigned_to=member, due_date=due, status="done")
    path = f"/tasks/{task.pk}/edit/"
    data = edit_data(task, due_date=today + timedelta(days=2))
    assert b"Reopen the task" in client.post(path, data).content
    task.refresh_from_db()
    assert task.due_date == due and task.was_on_time == (None if days is None else days != -1)
    assert b"Reopen the task" in client.post(path, {**data, "status": "todo"}).content
    assert client.post(path, edit_data(task, status="todo")).status_code == 302
    task.refresh_from_db()
    assert client.post(path, edit_data(task, due_date=today + timedelta(days=2))).status_code == 302
    task.refresh_from_db()
    assert task.completed_at is task.was_on_time is None and task.due_date == today + timedelta(days=2)


def test_deactivation_then_deletion(manager, member, client):
    task = Task.objects.create(title="Open", assigned_to=member, workload=9, priority="High")
    done = Task.objects.create(title="Past", assigned_to=member, status="done", workload=3)
    note = Comment.objects.create(author=member, task=done, text="History")
    member.is_active = False
    member.save(update_fields=["is_active"])
    task.refresh_from_db()
    done.refresh_from_db()
    assert (task.assigned_to_id, task.workload, task.priority) == (None, 0, "Medium")
    assert done.assigned_to == member and note.author_label == "member"
    stamp = done.completed_at
    member.delete()
    done.refresh_from_db()
    assert (done.assigned_to_id, done.workload, done.priority) == (None, 0, "Medium")
    assert done.completed_at == stamp
    assert b"Former employee" in client.get(f"/tasks/{done.pk}/").content


def test_retired_submission_key(client, manager):
    data = {"submission_key": uuid4(), "title": "Repeat", "status": "todo"}
    client.post("/tasks/create/", data)
    task = Task.objects.get()
    path = f"/tasks/{task.pk}/delete/"
    token = client.get(path).context["review_token"]
    assert client.post(path, {"expected_revision": task.revision, "post": "yes", "review_token": token}).status_code == 302
    assert DeletedSubmission.objects.get().key == data["submission_key"]
    assert client.post("/tasks/create/", data).status_code == 302
    assert not Task.objects.exists()
    client.post("/tasks/create/", {**data, "submission_key": uuid4()})
    assert Task.objects.get().title == "Repeat"


def test_demo_boundary(manager, client):
    demo = CustomUser.objects.create(username="demo", employee_id="D", is_demo=True, is_first_login=False)
    demo.groups.add(Group.objects.get(name="Manager"))
    data = {"title": "Test", "due_date": timezone.localdate(), "status": "todo"}
    for actor in (manager, demo):
        client.force_login(actor)
        assert client.post("/tasks/create/", {**data, "submission_key": uuid4()}).status_code == 302
        task = Task.objects.get(is_demo=actor.is_demo)
        assert task.assigned_to == actor
        assert client.get("/manager-dashboard/").context["total_tasks"] == 1
        assert list(client.get("/tasks/").context["tasks"]) == [task]
    assert client.get(f"/tasks/{Task.objects.get(is_demo=False).pk}/").status_code == 404
    assert AssignmentObservation.objects.count() == 2
    output = StringIO()
    call_command("assignment_report", stdout=output)
    assert "Observations: 1," in output.getvalue()


def test_profile_does_not_overwrite_employee_id(member):
    form = UserProfileForm({"name": "New name"}, instance=member)
    assert form.is_valid()
    CustomUser.objects.filter(pk=member.pk).update(employee_id="new")
    form.save()
    member.refresh_from_db()
    assert (member.employee_id, member.name) == ("new", "New name")


def test_inline_errors_and_permissions(client, member):
    task = Task.objects.create(title="Task", assigned_to=member)
    assert client.get("/users/").url.startswith("/login/")
    client.force_login(member)
    assert b"Manager access" in client.get("/users/").content
    response = client.post(f"/tasks/{task.pk}/update/", {"status": "bad"}, HTTP_HX_REQUEST="true")
    assert b"Invalid status" in response.content and b"<tr " in response.content
    assert b"<html" not in response.content and "X-Task-Saved" not in response
    with patch.object(Comment, "save", side_effect=OperationalError("disk I/O error")):
        with pytest.raises(OperationalError, match="disk I/O error"):
            client.post(f"/tasks/{task.pk}/", {"text": "Hello", "submission_key": uuid4()})


def test_reopening_after_employee_leaves(member, manager, client):
    task = Task.objects.create(title="Past", assigned_to=member, status="done")
    member.is_active = False
    member.save()
    task.refresh_from_db()
    assert client.post(f"/tasks/{task.pk}/update/", {"status": "todo", "expected_revision": 0}).status_code == 302
    task.refresh_from_db()
    assert task.assigned_to_id is None and task.workload == 0 and task.completed_at is None


def test_stale_card_and_row_do_not_reopen(manager, client):
    task = Task.objects.create(title="New", status="in_progress", assigned_to=manager)
    task.status = "done"
    save_and_score(task, fields={"status"})
    old = {"expected_revision": 0, "status": "todo"}
    card = client.post(f"/tasks/{task.pk}/status/htmx/", old)
    assert card.status_code == 409 and "Task changed" in card["X-Task-Error"]
    row = client.post(f"/tasks/{task.pk}/update/", old, HTTP_HX_REQUEST="true")
    assert b"Task changed" in row.content and b'value="done" selected' in row.content
    task.refresh_from_db()
    assert task.status == "done" and task.revision == 1
