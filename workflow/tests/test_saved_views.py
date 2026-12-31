from urllib.parse import urlencode

import pytest
from django.contrib.auth.models import Group
from django.test import Client

from accounts.models import CustomUser
from workflow.models import SavedTaskView, Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def user(client):
    user = CustomUser.objects.create(username="boss", employee_id="B", is_first_login=False)
    user.groups.add(Group.objects.create(name="Manager"))
    client.force_login(user)
    return user


def test_preset_is_live_and_reopens_without_pagination(client, user):
    url = "/tasks/views/?state=open&sort=priority&due=today&page=9&done_page=2&next=/admin/"
    client.post(url, {"name": "  Today  "})
    view = SavedTaskView.objects.get()
    assert view.name == "Today"
    assert view.filters == {"state": "open", "sort": "priority", "due": "today"}
    for path in ("/tasks/", "/kanban/"):
        response = client.get(path)
        link = response.context["saved_views"][0].url
        assert link.startswith(path + "?") and "page" not in link and "next" not in link
        assert client.get(link).context["state"] == "open"
    client.post("/tasks/views/?state=open", {"name": "today"})
    assert SavedTaskView.objects.count() == 1


def test_default_shared_across_sessions_and_surfaces(client, user):
    client.post("/tasks/views/?state=open", {"name": "Open"})
    client.post("/tasks/views/?priority=High", {"name": "Urgent"})
    other = Client()
    other.force_login(user)
    for view in SavedTaskView.objects.all():
        path = f"/tasks/views/{view.pk}/"
        client.post(path, {"action": "default"})
        assert SavedTaskView.objects.get(is_default=True) == view
        for surface in ("/tasks/", "/kanban/"):
            assert other.get(surface).url == surface + "?" + urlencode(view.filters)
            assert other.get(surface + "?all=1").status_code == 200
            assert other.get(surface + "?state=done").context["state"] == "done"
    task = Task.objects.create(title="Current high", priority="High")
    assert b"/kanban/?all=1#lane-todo" in other.get("/dashboard/").content
    assert b"/tasks/?all=1" in other.get("/").content
    assert b"Current high" in other.get("/tasks/", follow=True).content
    client.post(path, {"action": "rename", "name": "Needs attention"})
    assert b"Needs attention" in other.get("/kanban/", follow=True).content
    client.post(path, {"action": "unset"})
    assert other.get("/tasks/").status_code == 200
    client.post(path, {"action": "default"})
    client.post(path, {"action": "delete"})
    assert other.get("/kanban/").status_code == 200
    assert Task.objects.filter(pk=task.pk).exists()


def test_view_is_private_and_workspace_scoped(client, user):
    user.is_superuser = True
    user.save()
    client.post("/tasks/views/?state=open", {"name": "Only real"})
    view = SavedTaskView.objects.get()
    path = f"/tasks/views/{view.pk}/"
    client.post(path, {"action": "default"})
    assert b"Only real" not in client.get("/demo/tasks/").content
    assert client.post("/demo" + path, {"action": "delete"}).status_code == 404
    client.post("/demo/tasks/views/?due=overdue", {"name": "Demo only", "surface": "board"})
    demo = SavedTaskView.objects.get(is_demo=True)
    client.post(f"/demo/tasks/views/{demo.pk}/", {"action": "default"})
    assert client.get("/demo/kanban/").url == "/demo/kanban/?due=overdue"
    assert client.get("/tasks/").url == "/tasks/?state=open"
    member = CustomUser.objects.create(username="other", employee_id="O", is_first_login=False)
    client.force_login(member)
    assert b"Only real" not in client.get("/tasks/").content
    for action in ("rename", "default", "unset", "delete"):
        assert client.post(path, {"action": action, "name": "Stolen"}).status_code == 404
    assert client.post("/demo/tasks/views/?state=open", {"name": "No"}).status_code == 403
    assert SavedTaskView.objects.count() == 2


def test_owner_deleted_and_manager_access_revoked(client, user):
    owner = CustomUser.objects.create(username="person", employee_id="P", is_first_login=False)
    url = f"/tasks/views/?owner={owner.pk}"
    client.post(url, {"name": "Person"})
    view = SavedTaskView.objects.get()
    client.post(f"/tasks/views/{view.pk}/", {"action": "default"})
    owner.delete()
    for path in ("/tasks/", "/kanban/"):
        response = client.get(path, follow=True)
        assert response.context["unavailable_owner"]
        assert b"Owner unavailable" in response.content
    user.groups.clear()
    response = client.get("/tasks/")
    assert response.context["saved_views"][0].url is None
    assert b"requires manager access" in response.content
    client.post("/tasks/views/?owner=unassigned", {"name": "Forbidden"})
    assert SavedTaskView.objects.count() == 1


def test_invalid_filters_csrf_and_mutation_methods(client, user):
    for query in ("", "state=bad", "due=bad", "priority=bad", "owner=999999", "sort=bad"):
        client.post("/tasks/views/?" + query, {"name": "Invalid"})
    assert not SavedTaskView.objects.exists()
    assert client.get("/tasks/views/").status_code == 405
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(user)
    assert strict.post("/tasks/views/?state=open", {"name": "No token"}).status_code == 403


def test_member_can_save_search_without_exposing_other_tasks(client, user):
    user.groups.clear()
    Task.objects.create(title="Billing & sales", assigned_to=user)
    Task.objects.create(title="Billing & private")
    client.post("/tasks/views/?q=Billing+%26&sort=due_date&page=2", {"name": "Billing"})
    saved = SavedTaskView.objects.get()
    assert saved.filters == {"q": "Billing &", "sort": "due_date"}
    for path in ("/tasks/", "/kanban/"):
        view = client.get(path).context["saved_views"][0]
        response = client.get(view.url)
        assert b"Billing &amp; sales" in response.content and b"private" not in response.content
        assert "page=" not in view.url


def test_failed_rename_preserves_the_default(client, user):
    client.post("/tasks/views/?due=today", {"name": "Today"})
    client.post("/tasks/views/?due=overdue", {"name": "Late"})
    saved = SavedTaskView.objects.get(name="Late")
    path = f"/tasks/views/{saved.pk}/"
    client.post(path, {"action": "default"})
    for invalid in ("", "  ", "today", "x" * 61):
        client.post(path, {"action": "rename", "name": invalid})
        saved.refresh_from_db()
        assert saved.name == "Late" and saved.is_default
