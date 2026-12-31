from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import CustomUser, SignupRequest
from workflow.models import Comment, Task, TaskEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(client):
    manager = CustomUser.objects.create(username="manager", employee_id="M", is_first_login=False)
    manager.groups.add(Group.objects.create(name="Manager"))
    client.force_login(manager)
    return manager


def measure(client, path):
    with CaptureQueriesContext(connection) as queries:
        response = client.get(path)
    assert response.status_code == 200
    return response, [q["sql"] for q in queries]


def test_task_list_and_directory_queries_do_not_grow(client, manager):
    Task.objects.create(title="First", assigned_to=manager)
    counts = {}
    for path in ("/tasks/", "/users/"):
        _, sql = measure(client, path)
        counts[path] = len(sql)

    group = Group.objects.create(name="Member")
    for i in range(24):
        member = CustomUser.objects.create(username=f"member{i}", employee_id=str(i))
        member.groups.add(group)
        Task.objects.create(title=f"Item {i}", assigned_to=member)

    for path in counts:
        response, sql = measure(client, path)
        assert len(sql) == counts[path] <= 10
        assert b"member23" in response.content
        if path == "/tasks/":
            assert sum("auth_group" in query for query in sql) == 2
        else:
            assert response.content.count(b">Member</span>") == 24
            assert sum("auth_group" in query for query in sql) == 3


def test_permission_refreshes_between_requests(client, manager):
    Task.objects.create(title="Not assigned")
    assert b"Not assigned" in client.get("/tasks/").content
    manager.groups.clear()
    assert b"Not assigned" not in client.get("/tasks/").content
    assert client.get("/manager-dashboard/").status_code == 403


def test_dashboard_totals_and_query_budget(client, manager):
    Task.objects.create(title="Open", status="todo", priority="High", assigned_to=manager)
    Task.objects.create(title="Working", status="in_progress")
    for offset in (None, -1, 1):
        due = None if offset is None else timezone.localdate() + timedelta(days=offset)
        Task.objects.create(title="Done", status="done", priority="Low", due_date=due, is_demo=True)
    response, sql = measure(client, "/manager-dashboard/")
    expected = dict(total_tasks=2, pending_tasks=2, completed_tasks=0, total_users=1,
                    todo_count=1, in_progress_count=1, done_count=0,
                    high_count=1, medium_count=1, low_count=0)
    assert all(response.context[k] == v for k, v in expected.items())
    assert response.context["demo_counts"] == dict(total=0, on_time=0, late=0, undated=0)
    # One aggregate and one bounded top-five owner query, independent of team size.
    assert len(sql) <= 7
    assert sum("workflow_task" in q for q in sql) == 2
    assert list(response.context["workloads"]) == [
        {"assigned_to_id": manager.pk, "assigned_to__username": "manager", "total": 1}
    ]
    manager.groups.clear()
    personal, sql = measure(client, "/dashboard/")
    assert personal.context["total_tasks"] == personal.context["pending_tasks"] == 1
    assert personal.context["completed_tasks"] == 0
    assert sum("workflow_task" in q for q in sql) == 1


def test_board_pages_completed_history(client, manager):
    Task.objects.create(title="Open task", assigned_to=manager)
    Task.objects.create(title="In progress", status="in_progress", assigned_to=manager)
    timestamp = timezone.now()
    Task.objects.bulk_create([
        Task(title=f"Finished {i:03}", status="done", completed_at=timestamp, assigned_to=manager)
        for i in range(26)
    ])
    Task.objects.create(title="Private history", status="done")
    manager.groups.clear()
    first, sql = measure(client, "/kanban/")
    assert sum("workflow_savedtaskview" in query for query in sql) == 1
    assert len(sql) <= 8
    assert b"Finished 025" in first.content and b"Finished 000" not in first.content
    assert b"done_page=2" in first.content
    assert first.content.count(b'data-task-id="') == 27
    second, sql2 = measure(client, "/kanban/?done_page=2")
    assert len(sql2) == len(sql)
    assert b"Finished 000" in second.content and b"Finished 025" not in second.content
    for response in (first, second):
        assert b"Open task" in response.content and b"In progress" in response.content
        assert b"Private history" not in response.content
        assert response.context["done_page"].paginator.count == 26
    assert client.get("/kanban/?done_page=bad").status_code == 200


def test_board_pages_are_independent_and_permission_scoped(client, manager):
    manager.groups.clear()
    Task.objects.bulk_create([
        Task(title=f"{status} {n}", status=status, assigned_to=manager)
        for status in ("todo", "in_progress") for n in range(52)
    ])
    Task.objects.create(title="Hidden")
    page, sql = measure(client, "/kanban/?todo_page=2&in_progress_page=3")
    assert len(sql) <= 7
    assert page.context["todo"].paginator.count == 52
    assert len(page.context["todo"]) == 25
    assert len(page.context["in_progress"]) == 2
    assert b"Hidden" not in page.content
    assert b"todo_page=3&amp;in_progress_page=3" in page.content
    assert b"todo_page=2&amp;in_progress_page=2" in page.content
    assert page.content.count(b'data-task-id="') == 27


def test_paged_comments_people_and_approvals(client, manager):
    manager.is_superuser = True
    manager.save()
    task = Task.objects.create(title="Long thread")
    Comment.objects.bulk_create([Comment(task=task, text=str(n)) for n in range(26)])
    CustomUser.objects.bulk_create([CustomUser(username=str(n), employee_id=str(n)) for n in range(26)])
    SignupRequest.objects.bulk_create([SignupRequest(name=str(n), employee_id=f"R{n}") for n in range(26)])
    for path, name in [(f"/tasks/{task.pk}/", "comments"), ("/users/", "users"),
                       ("/pending-requests/", "requests")]:
        first = client.get(path).context[name]
        second = client.get(path, {"comments" if name == "comments" else "page": 2}).context[name]
        assert first.paginator.count == 26
        assert len(first) == 25 and len(second) == 1
        assert second[0] not in first


def test_workload_ranking_breaks_ties_by_id(client, manager):
    people = CustomUser.objects.bulk_create([
        CustomUser(username=f"user{i}", employee_id=f"person{i}") for i in range(6)
    ])
    Task.objects.bulk_create([
        Task(title="Open", assigned_to=user) for user in people
    ] + [
        Task(title="Extra", assigned_to=people[-1], status="in_progress"),
        Task(title="Closed", assigned_to=people[-2], status="done"),
        Task(title="Synthetic", assigned_to=people[-2], is_demo=True),
        Task(title="Vacant"),
    ])
    rows = client.get("/manager-dashboard/").context["workloads"]
    assert [(row["assigned_to__username"], row["total"]) for row in rows] == [
        ("user5", 2), ("user0", 1), ("user1", 1), ("user2", 1), ("user3", 1),
    ]


def test_board_page_preserves_priority_deadline_and_id_order(client, manager):
    today = timezone.localdate()
    tasks = Task.objects.bulk_create([
        Task(title=f"Task {i}", assigned_to=manager, priority="High", due_date=today)
        for i in range(26)
    ])
    undated = Task.objects.create(title="Later", assigned_to=manager, priority="High")
    medium = Task.objects.create(title="Medium", assigned_to=manager, priority="Medium", due_date=today)
    Task.objects.create(title="Hidden", assigned_to=manager, is_demo=True, priority="High")
    page = client.get("/kanban/?todo_page=2").context["todo"]
    assert page.paginator.count == 28
    assert list(page) == [tasks[-1], undated, medium]


@pytest.mark.parametrize(("path", "root"), [("/tasks/", b'class="queue"'), ("/kanban/", b'id="board-content"')])
def test_result_fragments_are_scoped_and_cache_separated(client, manager, path, root):
    Task.objects.create(title="Visible task", assigned_to=manager)
    Task.objects.create(title="Private task")
    Task.objects.create(title="Demo task", assigned_to=manager, is_demo=True)
    Task.objects.create(title="Different", assigned_to=manager)
    manager.groups.clear()
    url = path + "?q=task"
    full = client.get(url)
    partial = client.get(url, HTTP_X_TASK_RESULTS="1")
    assert partial.status_code == full.status_code == 200
    assert partial["X-Task-User"] == str(manager.pk)
    assert "X-Task-User" not in full
    for response in (full, partial):
        assert "X-Task-Results" in response["Vary"]
        assert root in response.content and b"Visible task" in response.content
        assert all(name not in response.content for name in (b"Private task", b"Demo task", b"Different"))
    assert b"<html" in full.content.lower() and b"<html" not in partial.content.lower()
    assert len(partial.content) < len(full.content)
    client.logout()
    assert client.get(url, HTTP_X_TASK_RESULTS="1").status_code == 302


def test_large_history_is_paginated_with_constant_queries(client, manager):
    task = Task.objects.create(title="History", assigned_to=manager)
    url = f"/tasks/{task.pk}/?history="
    TaskEvent.objects.bulk_create([TaskEvent(task=task, kind="started") for _ in range(10)])
    first, queries = measure(client, url + "1")
    TaskEvent.objects.bulk_create([TaskEvent(task=task, kind="started") for _ in range(990)])
    last, deep_queries = measure(client, url + "100")
    assert len(deep_queries) == len(queries)
    assert last.context["events"].paginator.count == 1000
    assert list(first.context["events"]) == list(last.context["events"])
    assert last.content.count(b"<strong>Started</strong>") == 10
