from datetime import timedelta

import pytest
from django.contrib.auth.models import Group
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import CustomUser
from workflow.models import Task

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
            assert sum("auth_group" in query for query in sql) == 1
        else:
            assert response.content.count(b">Member</span>") == 24
            assert sum("auth_group" in query for query in sql) == 2


def test_permission_refreshes_between_requests(client, manager):
    Task.objects.create(title="Not assigned")
    assert b"Not assigned" in client.get("/tasks/").content
    manager.groups.clear()
    assert b"Not assigned" not in client.get("/tasks/").content
    assert client.get("/manager-dashboard/").status_code == 302


def test_dashboard_totals_and_query_budget(client, manager):
    Task.objects.create(title="Open", status="todo", priority="High", assigned_to=manager)
    Task.objects.create(title="Working", status="in_progress")
    for offset in (None, -1, 1):
        due = None if offset is None else timezone.localdate() + timedelta(days=offset)
        Task.objects.create(title="Done", status="done", priority="Low", due_date=due, is_demo=True)
    response, sql = measure(client, "/manager-dashboard/")
    expected = dict(total_tasks=5, pending_tasks=2, completed_tasks=3, total_users=1,
                    todo_count=1, in_progress_count=1, done_count=3,
                    high_count=1, medium_count=1, low_count=3)
    assert all(response.context[k] == v for k, v in expected.items())
    assert response.context["demo_counts"] == dict(total=3, on_time=1, late=1, undated=1)
    assert len(sql) <= 6
    assert sum("workflow_task" in q for q in sql) == 1
    manager.groups.clear()
    personal, sql = measure(client, "/dashboard/")
    assert personal.context["total_tasks"] == personal.context["pending_tasks"] == 1
    assert personal.context["completed_tasks"] == 0
    assert sum("workflow_task" in q for q in sql) == 1


def test_board_pages_only_completed_history(client, manager):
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
    assert len(sql) <= 7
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
