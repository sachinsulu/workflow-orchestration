from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone

from accounts.models import CustomUser
from accounts.permissions import assignment_candidates
from workflow.models import Comment, Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def root(client):
    user = CustomUser.objects.create(username="root", employee_id="R", is_first_login=False,
                                     is_superuser=True, is_staff=True)
    client.force_login(user)
    return user


@pytest.fixture
def owner():
    return CustomUser.objects.create(username="worker", employee_id="W", is_first_login=False)


def move(client, task, status, prefix=""):
    response = client.post(f"{prefix}/tasks/{task.pk}/update/", {
        "status": status, "expected_revision": task.revision,
    })
    task.refresh_from_db()
    return response


def edit(client, task, **changes):
    response = client.post(f"/tasks/{task.pk}/edit/", {
        "title": task.title, "status": task.status, "due_date": task.due_date or "",
        "assigned_to": task.assigned_to_id or "", "expected_revision": task.revision, **changes,
    })
    task.refresh_from_db()
    return response


@pytest.mark.parametrize("admin", [False, True])
def test_creation_ignores_supplied_status(client, root, owner, admin):
    path = reverse("admin:workflow_task_add") if admin else "/tasks/create/"
    assert b'name="status"' not in client.get(path).content
    for state in ("done", "in_progress", None):
        data = {"title": "New", "submission_key": uuid4()}
        if state:
            data["status"] = state
        assert client.post(path, data).status_code == 302
        task = Task.objects.get(submission_id=data["submission_key"])
        assert (task.status, task.assigned_to, task.priority) == ("todo", owner, "Medium")
        assert task.completed_at is None
        event = task.events.get()
        assert (event.kind, event.owner_label, event.reason) == ("assigned", "worker", "Automatic assignment")


@pytest.mark.parametrize("route", ["update", "row", "kanban", "edit", "admin"])
def test_direct_completion_rejected_without_writes(client, root, owner, route):
    task = Task.objects.create(title="Blocked", assigned_to=owner, priority="High")
    path = f"/tasks/{task.pk}/"
    urls = {"admin": reverse("admin:workflow_task_change", args=[task.pk]),
            "kanban": path + "status/htmx/", "edit": path + "edit/"}
    response = client.post(urls.get(route, path + "update/"), {
        "title": "Wrong", "status": "done", "assigned_to": owner.pk, "expected_revision": 0,
    }, HTTP_HX_REQUEST="true" if route == "row" else "")
    assert response.status_code in (200, 409)
    assert "X-Task-Saved" not in response
    task.refresh_from_db()
    assert (task.title, task.status, task.priority, task.revision) == ("Blocked", "todo", "High", 0)
    assert not task.events.exists()


@pytest.mark.parametrize("demo", [False, True])
def test_member_cannot_reopen_but_can_comment(client, root, owner, demo):
    owner.is_demo = demo
    owner.save()
    task = Task.objects.create(title="Lifecycle", assigned_to=owner, is_demo=demo)
    client.force_login(owner)
    for status in ("in_progress", "done", "done"):
        assert move(client, task, status).status_code == 302
    assert list(task.events.values_list("kind", flat=True)) == ["completed", "started"]
    assert task.was_on_time is None
    assert move(client, task, "todo").status_code == 409
    assert client.post(f"/tasks/{task.pk}/status/htmx/", {
        "status": "todo", "expected_revision": task.revision,
    }).status_code == 409
    assert client.post(f"/tasks/{task.pk}/", {"text": "Done", "submission_key": uuid4()}).status_code == 302
    assert task.comments.count() == 1
    client.force_login(root)
    assert move(client, task, "todo", "/demo" if demo else "").status_code == 302
    assert task.completed_at is None and task.events.count() == 3
    assert task.events.last().owner_label == owner.username
    if demo:
        assert task.events.first().actor_label == "Workspace administrator"


def test_deadline_attribution_and_rollback(client, root, owner):
    today = timezone.localdate()
    late = today - timedelta(days=2)
    task = Task.objects.create(title="Extend", status="in_progress", assigned_to=owner, due_date=late)
    assert edit(client, task, due_date=today, status="done").status_code == 200
    assert task.due_date == late and task.status == "in_progress"
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError):
        assert edit(client, task, due_date=today).status_code == 503
    assert task.revision == 0 and not task.events.exists()
    assert edit(client, task, due_date=today).status_code == 302
    event = task.events.get()
    assert (event.previous_due_date, event.due_date, event.actor_label) == (late, today, "root")
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError):
        assert move(client, task, "done").status_code == 503
    assert task.status == "in_progress" and task.events.count() == 1
    assert move(client, task, "done").status_code == 302
    assert task.original_was_on_time is False and task.was_on_time is True
    for changes in ({"title": "New"}, {"description": "New"}, {"assigned_to": ""}, {"due_date": ""}):
        response = edit(client, task, **changes)
        assert b"Reopen the task" in response.content and task.revision == 2
    assert move(client, task, "todo").status_code == 302
    assert client.get("/manager-dashboard/").context["final_dated"] == 0
    other = CustomUser.objects.create(username="second", employee_id="S", is_first_login=False)
    assert edit(client, task, assigned_to=other.pk).status_code == 302
    for state in ("in_progress", "done"):
        assert move(client, task, state).status_code == 302
    owner.delete()
    assert list(task.events.filter(kind="completed").values_list("owner_label", flat=True)) == ["second", "worker"]
    report = client.get("/manager-dashboard/").context
    assert (report["original_dated"], report["original_met"], report["final_dated"], report["final_met"]) == (1, 0, 1, 1)


def test_assignment_retry_and_account_release(client, root):
    employee = CustomUser.objects.create(username="new", employee_id="N")
    task = Task.objects.create(title="Release")
    url = f"/tasks/{task.pk}/assign/"
    assert move(client, task, "in_progress").status_code == 409
    assert edit(client, task, assigned_to=employee.pk).status_code == 200
    assert client.post(url, {"expected_revision": 0}).status_code == 302
    task.refresh_from_db()
    assert task.assigned_to is None and not assignment_candidates().exists()
    employee.is_first_login = False
    employee.save()
    employee.groups.add(Group.objects.create(name="Manager"))
    assert client.post(url, {"expected_revision": task.revision}).status_code == 302
    task.refresh_from_db()
    assert task.assigned_to == employee and task.priority == "Medium"
    assert client.post(url, {"expected_revision": task.revision}).status_code == 409
    assert move(client, task, "in_progress").status_code == 302
    employee.is_active = False
    employee.save()
    task.refresh_from_db()
    assert (task.status, task.assigned_to, task.workload) == ("todo", None, 0)
    directory = client.get("/users/")
    assert b"Inactive" in directory.content and directory.context["eligible_count"] == 0
    employee.is_active = True
    employee.save()
    employee.groups.clear()
    client.force_login(employee)
    assert move(client, task, "in_progress").status_code == 404
    assert client.post(url, {"expected_revision": task.revision}).status_code == 403


def test_peer_workload_matches_full_refresh(client, root, owner):
    other = CustomUser.objects.create(username="other", employee_id="O", is_first_login=False)
    due = timezone.localdate()
    peers = [Task.objects.create(title="Peer", assigned_to=user, due_date=due) for user in (owner, other)]
    call_command("refresh_priorities")
    task = Task.objects.create(title="Work", due_date=due)

    def check(expected):
        current = list(Task.objects.filter(pk__in=[p.pk for p in peers]).order_by("pk").values_list("workload", "priority"))
        assert [w for w, _ in current] == expected
        call_command("refresh_priorities")
        assert current == list(Task.objects.filter(pk__in=[p.pk for p in peers]).order_by("pk").values_list("workload", "priority"))

    edit(client, task, assigned_to=owner.pk)
    check([1, 0])
    edit(client, task, assigned_to=other.pk)
    check([0, 1])
    move(client, task, "in_progress")
    move(client, task, "done")
    check([0, 0])
    move(client, task, "todo")
    check([0, 1])
    path = f"/tasks/{task.pk}/delete/"
    token = client.get(path).context["review_token"]
    assert client.post(path, {"expected_revision": task.revision, "post": "yes", "review_token": token}).status_code == 302
    check([0, 0])


@pytest.mark.parametrize("admin", [True, False])
def test_stale_delete_keeps_history_and_comments(client, root, owner, admin):
    task = Task.objects.create(title="Task", assigned_to=owner, status="in_progress")
    path = reverse("admin:workflow_task_delete", args=[task.pk]) if admin else f"/tasks/{task.pk}/delete/"
    if admin:
        assert b'name="expected_revision"' in client.get(path).content
    Comment.objects.create(task=task, author=owner, text="Evidence")
    move(client, task, "done")
    for data in ({}, {"expected_revision": 0}):
        assert client.post(path, {"post": "yes", **data}).status_code == 409
    assert task.comments.count() == task.events.count() == 1
    token = client.get(path).context["review_token"]
    assert client.post(path, {"post": "yes", "expected_revision": 1, "review_token": token}).status_code == 302
    assert not Task.objects.exists()


def test_comment_key_and_scope(client, root, owner):
    task = Task.objects.create(title="Notes", assigned_to=owner)
    path = f"/tasks/{task.pk}/"
    data = {"text": "Acknowledged", "submission_key": uuid4()}
    for _ in range(2):
        assert client.post(path, data).status_code == 302
    assert task.comments.count() == 1
    other = Task.objects.create(title="Other")
    assert client.post(f"/tasks/{other.pk}/", data).status_code == 409
    client.force_login(owner)
    assert client.post(path, data).status_code == 409
    assert client.post(path, {**data, "submission_key": uuid4()}).status_code == 302
    assert task.comments.count() == 2


def test_filters_and_delete_last_row(client, root, owner):
    assert b"Edit profile" in client.get("/profile/").content
    Task.objects.bulk_create([Task(title="Sample", assigned_to=owner) for _ in range(26)])
    task = Task.objects.latest("pk")
    assert edit(client, task).status_code == 302
    assert b"No changes made" in client.get("/tasks/").content and task.revision == 0
    query = f"q=Sample&sort=status&owner={owner.pk}&page=2"
    path = f"/tasks/{task.pk}/delete/?{query}"
    review = client.get(path)
    assert review.context["cancel_url"] == "/tasks/?" + query
    result = client.post(path, {"expected_revision": 0, "post": "yes", "review_token": review.context["review_token"]})
    assert result.url == "/tasks/?" + query[:-1] + "1"
    invalid = client.get("/tasks/?owner=unknown")
    assert not invalid.context["tasks"] and b"Owner unavailable" in invalid.content
    dated = Task.objects.create(title="Today", due_date=timezone.localdate(), assigned_to=owner)
    for path, key in [("/tasks/?sort=due_date", "tasks"), ("/tasks/?sort=priority", "tasks"), ("/kanban/", "todo")]:
        assert client.get(path).context[key][0] == dated


def test_delete_rolls_back_peer_scoring_failure(client, root, owner):
    task = Task.objects.create(title="Delete", assigned_to=owner)
    peer = Task.objects.create(title="Keep", assigned_to=owner, workload=1)
    path = f"/tasks/{task.pk}/delete/"
    data = {"expected_revision": 0, "post": "yes", "review_token": client.get(path).context["review_token"]}
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError):
        response = client.post(path, data)
    assert response.status_code == 503 and b"Deletion rolled back" in response.content
    task.refresh_from_db()
    assert task.revision == 0
    edit(client, task, title="Changed")
    assert client.post(path, data).status_code == 409
    assert Task.objects.filter(pk=peer.pk, workload=1).exists()


def test_first_login_then_assignment_and_release_on_delete(client, root, owner):
    owner.is_first_login = True
    owner.set_password("temporary-password")
    owner.save()
    task = Task.objects.create(title="Ready")
    path = f"/tasks/{task.pk}/assign/"
    assert not assignment_candidates().exists()
    client.force_login(owner)
    password = uuid4().hex
    response = client.post("/change-password/", {"new_password1": password, "new_password2": password})
    assert response.status_code == 302 and assignment_candidates().get() == owner
    client.force_login(root)
    assert client.post(path, {"expected_revision": 0}).status_code == 302
    task.refresh_from_db()
    assert move(client, task, "in_progress").status_code == 302
    owner.delete()
    task.refresh_from_db()
    assert (task.status, task.assigned_to_id, task.workload) == ("todo", None, 0)


def test_initially_undated_task_only_enters_final_denominator(client, root, owner):
    task = Task.objects.create(title="Undated", assigned_to=owner)
    assert edit(client, task, due_date=timezone.localdate()).status_code == 302
    assert task.original_deadline_known and task.original_due_date is None
    for status in ("in_progress", "done"):
        assert move(client, task, status).status_code == 302
    report = client.get("/manager-dashboard/").context
    assert report["original_dated"] == 0 and report["final_met"] == 1


def test_status_sort_and_profile_protection(client, root, owner):
    for state in ("done", "in_progress", "todo"):
        Task.objects.create(title=state, status=state, assigned_to=owner)
    page = client.get("/tasks/?sort=status")
    assert [task.status for task in page.context["tasks"]] == ["todo", "in_progress", "done"]
    response = client.post("/profile/edit/", {
        "name": "Updated", "employee_id": "Wrong", "username": "Wrong", "is_superuser": "false",
    })
    assert response.status_code == 302
    root.refresh_from_db()
    assert root.name == "Updated" and root.is_superuser and root.username == "root" and root.employee_id == "R"


def test_assignment_retry_is_scoped_and_rolls_back(client, root, owner):
    demo = CustomUser.objects.create(username="sample", employee_id="D", is_demo=True, is_first_login=False)
    task = Task.objects.create(title="Demo only", is_demo=True)
    path = f"/tasks/{task.pk}/assign/"
    assert client.post(path, {"expected_revision": 0}).status_code == 404
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError):
        assert client.post("/demo" + path, {"expected_revision": 0}).status_code == 503
    task.refresh_from_db()
    assert task.revision == 0 and task.assigned_to_id is None
    assert client.post("/demo" + path, {"expected_revision": 0}).status_code == 302
    task.refresh_from_db()
    assert task.assigned_to == demo and task.priority == "Medium" and task.revision == 1


def review_deletion(client, path, task):
    response = client.get(path)
    assert response.status_code == 200
    assert task.title.encode() in response.content
    assert b"permanently removes" in response.content
    return {"review_token": response.context["review_token"], "expected_revision": task.revision, "post": "yes"}


@pytest.mark.parametrize("admin", [False, True])
def test_discussion_changes_require_new_confirmation(client, root, owner, admin):
    task = Task.objects.create(title="Invoice", assigned_to=owner, status="in_progress")
    move(client, task, "done")
    path = reverse("admin:workflow_task_delete", args=[task.pk]) if admin else f"/tasks/{task.pk}/delete/"
    member = type(client)()
    member.force_login(owner)
    assert member.get(f"/tasks/{task.pk}/delete/").status_code == 403
    data = review_deletion(client, path, task)
    assert client.post(path, {**data, "review_token": "wrong"}).status_code == 409
    original = task.revision
    comment = {"text": "Please check", "submission_key": uuid4()}
    assert member.post(f"/tasks/{task.pk}/", comment).status_code == 302
    task.refresh_from_db()
    assert task.revision == original and task.discussion_revision == 1
    assert client.post(path, data).status_code == 409
    assert task.comments.count() == task.events.count() == 1
    data = review_deletion(client, path, task)
    item = task.comments.get()
    item.text = "Corrected"
    item.save()
    assert client.post(path, data).status_code == 409
    data = review_deletion(client, path, task)
    other = Task.objects.create(title="Other")
    other_path = reverse("admin:workflow_task_delete", args=[other.pk]) if admin else f"/tasks/{other.pk}/delete/"
    other_data = review_deletion(client, other_path, other)
    item.task = other
    item.save()
    assert client.post(path, data).status_code == 409
    assert client.post(other_path, other_data).status_code == 409
    data = review_deletion(client, other_path, other)
    item.delete()
    assert client.post(other_path, data).status_code == 409
    assert client.post(path, review_deletion(client, path, task)).status_code == 302
    assert Task.objects.get() == other


def test_confirmation_bound_to_actor_task_and_revision(client, root, owner):
    task = Task.objects.create(title="Original", assigned_to=owner)
    path = f"/tasks/{task.pk}/delete/"
    data = review_deletion(client, path, task)
    other = Task.objects.create(title="Same revision")
    assert client.post(f"/tasks/{other.pk}/delete/", data).status_code == 409
    owner.groups.add(Group.objects.create(name="Manager"))
    client.force_login(owner)
    assert client.post(path, data).status_code == 409
    client.force_login(root)
    assert edit(client, task, title="Updated").status_code == 302
    assert client.post(path, {**data, "expected_revision": task.revision}).status_code == 409
    assert Task.objects.count() == 2


def test_handoff_sequence_and_access(client, root, owner):
    second = CustomUser.objects.create(username="next", employee_id="N", is_first_login=False)
    data = {"title": "Handoff", "assigned_to": owner.pk, "submission_key": uuid4()}
    for _ in range(2):
        assert client.post("/tasks/create/", data).status_code == 302
    task = Task.objects.get()
    url = f"/tasks/{task.pk}/"
    client.force_login(owner)
    for _ in range(2):
        assert move(client, task, "in_progress").status_code == 302
    client.force_login(root)
    with patch("workflow.services.scoring.predict_task_priority", side_effect=RuntimeError):
        assert edit(client, task, assigned_to=second.pk).status_code == 503
    assert task.assigned_to == owner and task.events.count() == 2
    assert edit(client, task, assigned_to=second.pk).status_code == 302
    client.force_login(owner)
    assert client.get(url + "?history=1").status_code == 404
    client.force_login(second)
    assert b"Reassigned" in client.get(url + "?history=1").content
    second.is_active = False
    second.save(update_fields=["is_active"])
    task.refresh_from_db()
    assert task.assigned_to_id is None and task.status == "todo"
    assert list(task.events.order_by("pk").values_list("kind", "actor_label", flat=False)) == [
        ("assigned", "root"), ("started", "worker"), ("reassigned", "root"),
        ("released", "System"), ("returned", "System"),
    ]
    change = task.events.get(kind="reassigned")
    assert (change.previous_owner_label, change.owner_label) == ("worker", "next")
    release = task.events.get(kind="released")
    assert (release.previous_owner_label, release.reason) == ("next", "Account deactivated")
    client.force_login(root)
    assert client.post(url + "assign/", {"expected_revision": task.revision}).status_code == 302
    assert task.events.first().reason == "Automatic assignment retried"
    assert task.events.first().owner_label == "worker"
