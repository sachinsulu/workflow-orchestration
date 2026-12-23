from html import unescape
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
        assert (b"New Task" in client.get("/kanban/").content) == managing
        assert b"Update Status" in client.get(f"/tasks/{task.pk}/").content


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
    result = client.post(path + "?" + query, {"text": "Checked"})
    assert result.url == path + "?" + query
    result = client.post(path + "update/?" + query, {"status": "done", "expected_revision": task.revision})
    assert result.url == "/tasks/?" + query
