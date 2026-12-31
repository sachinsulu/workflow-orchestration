from datetime import timedelta
from html import unescape
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.utils import timezone

from accounts.models import CustomUser
from workflow.models import Task, TaskEvent

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager(client):
    manager = CustomUser.objects.create(username="boss", employee_id="B", is_first_login=False)
    manager.groups.add(Group.objects.create(name="Manager"))
    client.force_login(manager)
    return manager


def test_people_lookup_and_retained_selection(client, manager):
    people = CustomUser.objects.bulk_create([
        CustomUser(username=f"worker{i:02}", employee_id=f"E{i}", name="Sam Lee", is_first_login=False)
        for i in range(35)
    ])
    tasks = Task.objects.bulk_create([Task(assigned_to=p, title=p.username) for p in people])
    assert client.get("/tasks/create/").content.count(b"Sam Lee") == 24
    results = client.get("/tasks/people/?q=Sam").json()["people"]
    assert len(results) == len({row["label"] for row in results}) == 25
    selected = people[-1]
    assert client.get("/tasks/people/?q=E34").json()["people"] == [
        {"id": selected.pk, "label": "Sam Lee (@worker34)"}
    ]
    edit = client.get(f"/tasks/{tasks[-1].pk}/edit/")
    assert f'value="{selected.pk}" selected' in edit.content.decode()
    for url in ("/tasks/", "/kanban/"):
        page = client.get(url, {"owner": selected.pk})
        assert b"worker34" in page.content and not page.context["unavailable_owner"]
    response = client.post("/tasks/create/", {
        "title": "Manual choice", "assigned_to": selected.pk, "submission_key": uuid4(),
    }, follow=True)
    created = Task.objects.get(title="Manual choice")
    assert created.assigned_to == selected and created.priority in dict(Task.PRIORITY_CHOICES)
    assert f'href="/tasks/{created.pk}/">View created task' in response.content.decode()


def test_lookup_permissions_and_workspace_scope(client, manager):
    member = CustomUser.objects.create(username="member", employee_id="A", is_first_login=False)
    demo = CustomUser.objects.create(username="demo", employee_id="D", is_demo=True, is_first_login=False)
    excluded = CustomUser.objects.create(username="excluded", employee_id="X", is_first_login=False)
    excluded.groups.add(Group.objects.create(name="Admin"))
    CustomUser.objects.create(username="inactive", employee_id="I", is_active=False, is_first_login=False)
    Task.objects.create(title="Demo", assigned_to=demo, is_demo=True)
    assert {p["id"] for p in client.get("/tasks/people/").json()["people"]} == {manager.pk, member.pk}
    for path in ("/tasks/", "/kanban/"):
        empty = client.get(path, {"owner": member.pk, "state": "open"})
        assert not empty.context["unavailable_owner"] and b"@member" in empty.content
        assert client.get(path, {"owner": demo.pk}).context["unavailable_owner"]
    assert client.get("/demo/tasks/people/").status_code == 403
    for user in (member, excluded):
        client.force_login(user)
        assert client.get("/tasks/people/").status_code == 403
    manager.is_superuser = True
    manager.save()
    client.force_login(manager)
    for scope in ("owners", "assignment"):
        result = client.get("/demo/tasks/people/", {"scope": scope}).json()["people"]
        assert [r["id"] for r in result] == [demo.pk]


def test_open_deadline_filters_and_links(client, manager):
    today = timezone.localdate()
    for state in ("todo", "in_progress", "done"):
        for day in (today, today - timedelta(days=1), None):
            Task.objects.create(title="Invoice", priority="High", assigned_to=manager, status=state, due_date=day)
    for path, key in (("/kanban/", "in_progress"), ("/tasks/", "tasks")):
        for due, expected in (("overdue", today - timedelta(days=1)), ("today", today)):
            page = client.get(path, {"state": "in_progress", "owner": manager.pk, "q": "Invoice",
                                     "priority": "High", "due": due})
            assert [t.due_date for t in page.context[key]] == [expected]
    home = client.get("/")
    assert home.context["active_count"] == 3 and home.context["today_count"] == 2
    assert client.get("/manager-dashboard/").context["overdue_count"] == 2
    detail = client.get("/tasks/1/?source=board&state=todo&due=overdue&priority=High")
    assert 'href="/kanban/?state=todo&priority=High&due=overdue"' in unescape(detail.content.decode())


def test_history_is_loaded_on_demand_and_bounded(client, manager):
    task = Task.objects.create(title="History")
    TaskEvent.objects.bulk_create([TaskEvent(task=task, kind="reopened") for _ in range(23)])
    url = f"/tasks/{task.pk}/"
    assert b"Reopened" not in client.get(url).content
    assert client.get(url + "?history=1").content.count(b"Reopened") == 10
    assert client.get(url + "?history=3").content.count(b"Reopened") == 3
    manager.groups.clear()
    assert client.get(url + "?history=1").status_code == 404
