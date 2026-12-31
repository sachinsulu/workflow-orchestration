from html import unescape
from uuid import uuid4
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from django.contrib.auth.models import Group

from accounts.models import CustomUser
from workflow.models import Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def member(client):
    user = CustomUser.objects.create(username="sam", name="Sam Rai", employee_id="S", is_first_login=False)
    client.force_login(user)
    return user


def test_open_priority_order(client, member):
    for priority in ("Low", "High", "Medium"):
        Task.objects.create(title=priority, priority=priority, assigned_to=member)
    for path, key in [("/tasks/", "tasks"), ("/kanban/", "todo")]:
        assert [task.priority for task in client.get(path).context[key]] == ["High", "Medium", "Low"]


@pytest.mark.parametrize("sort", ["priority", "due_date", "status"])
def test_search_and_stable_ties(client, member, sort):
    query = "R&D + C#"
    tasks = [Task.objects.create(title=query, assigned_to=member) for _ in range(26)]
    Task.objects.create(title="Other", assigned_to=member)
    first = client.get("/tasks/", {"sort": sort, "q": query})
    page = first.context["tasks"]
    assert page.paginator.object_list.query.order_by[-1] == "pk"
    assert list(page) == tasks[:25]
    href = unescape(re.search(r'href="([^"]+)">Next</a>', first.content.decode()).group(1))
    assert parse_qs(urlsplit(href).query) == {"q": [query], "sort": [sort], "page": ["2"]}
    assert list(client.get("/tasks/" + href).context["tasks"]) == tasks[25:]


def test_controls_follow_role(client, member):
    task = Task.objects.create(title="Check", assigned_to=member)
    for managing in (False, True):
        if managing:
            manager = CustomUser.objects.create(username="boss", employee_id="B", is_first_login=False)
            manager.groups.add(Group.objects.create(name="Manager"))
            client.force_login(manager)
        row = client.get("/tasks/").content
        assert b"Sam Rai" in row and not re.search(rb"<select[^>]* disabled", row)
        assert (b"Delete" in row) == managing
        assert (b'href="/tasks/create/"' in client.get("/kanban/").content) == managing
        assert b"Update status" in client.get(f"/tasks/{task.pk}/").content


def test_signup_and_login(client):
    page = client.post("/signup/", {"name": "A", "employee_id": "A!"}).content
    assert b"Name must be at least 2 characters." in page
    assert b"Employee ID must be alphanumeric." in page
    assert b'value="A!"' in page and b'for="id_employee_id"' in page
    login = client.get("/login/").content
    assert b"Remember me" not in login and b"Forgot password" not in login


def test_display_name_fallback(member):
    member.first_name = "Samuel"
    assert member.display_name == "Sam Rai"
    member.name = ""
    assert member.display_name == "Samuel"
    member.first_name = ""
    assert member.display_name == "sam"


def test_detail_preserves_filtered_list_across_comment_and_status(client, member):
    task = Task.objects.create(title="R&D", assigned_to=member)
    query = "q=R%26D&sort=status&page=2"
    path = f"/tasks/{task.pk}/"
    detail = client.get(path + "?" + query + "&comments=2")
    assert f'href="/tasks/?{query}"' in unescape(detail.content.decode())
    result = client.post(path + "?" + query, {"text": "Checked", "submission_key": uuid4()})
    assert result.url == path + "?" + query + "#comments"
    result = client.post(path + "update/?" + query, {"status": "in_progress", "expected_revision": task.revision})
    assert result.url == "/tasks/?" + query


def test_queue_groups_before_pagination_and_marks_only_open_overdue_tasks(client, member):
    from datetime import timedelta
    from django.utils import timezone

    today = timezone.localdate()
    yesterday = today - timedelta(days=1)
    done = Task.objects.create(title="Finished", status="done", assigned_to=member, due_date=yesterday)
    active = Task.objects.create(title="Started", status="in_progress", assigned_to=member, due_date=today)
    undated = [Task.objects.create(title=str(i), assigned_to=member) for i in range(24)]
    late = Task.objects.create(title="Late", due_date=yesterday, assigned_to=member)
    first = client.get("/tasks/")
    assert list(first.context["tasks"]) == [late, *undated]
    assert first.content.count(b"<strong>Overdue</strong>") == 1
    second = client.get("/tasks/?page=2")
    assert list(second.context["tasks"]) == [active, done]
    assert b"<strong>Overdue</strong>" not in second.content


def test_queue_owner_scope_and_combined_filters(client, member):
    boss = CustomUser.objects.create(username="boss", employee_id="B", is_first_login=False)
    demo = CustomUser.objects.create(username="demo", employee_id="D", is_demo=True)
    mine = Task.objects.create(title="Review", assigned_to=member)
    Task.objects.create(title="Review", assigned_to=boss)
    Task.objects.create(title="Demo review", assigned_to=demo, is_demo=True)
    free = Task.objects.create(title="Free")
    response = client.get("/tasks/", {"owner": boss.pk})
    assert list(response.context["tasks"]) == [mine]
    assert b'name="owner"' not in response.content

    boss.groups.add(Group.objects.create(name="Manager"))
    client.force_login(boss)
    Task.objects.create(title="Unrelated", assigned_to=member)
    response = client.get("/tasks/", {"owner": member.pk, "q": "Review"})
    assert list(response.context["tasks"]) == [mine]
    assert set(response.context["owners"]) == {boss, member}
    assert list(client.get("/tasks/?owner=unassigned").context["tasks"]) == [free]
    assert b"Demo review" not in client.get("/tasks/", {"owner": demo.pk}).content
