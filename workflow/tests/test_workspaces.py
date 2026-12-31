from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.test import Client

from accounts.models import CustomUser
from workflow.models import Comment, Task

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin(client):
    user = CustomUser.objects.create(username="root", employee_id="R", is_superuser=True, is_first_login=False)
    client.force_login(user)
    return user


@pytest.fixture
def demo():
    employee = CustomUser.objects.create(username="sample", employee_id="D", is_demo=True, is_first_login=False)
    return Task.objects.create(title="Demo task", assigned_to=employee, is_demo=True)


def test_empty_real_workspace_and_demo_navigation(client, admin, demo):
    people = client.get("/users/")
    assert b"No employees in Real" in people.content and b"/demo/users/" in people.content
    assert b"sample" not in people.content
    assert b"sample" in client.get("/demo/users/").content
    assert b"Demo task" not in client.get("/tasks/?workspace=demo").content
    for path in ("/demo/", "/demo/tasks/", "/demo/kanban/"):
        page = client.get(path)
        assert b"Demo task" in page.content and b"/demo/tasks/create/" in page.content
        assert b"/pending-requests/" not in page.content
    dashboard = client.get("/demo/manager-dashboard/")
    assert dashboard.context["total_tasks"] == dashboard.context["total_users"] == 1
    assert client.get("/manager-dashboard/").context["total_tasks"] == 0
    admin.refresh_from_db()
    assert not admin.is_demo


@pytest.mark.parametrize("role", ["Member", "Manager", "Admin", "Demo manager"])
def test_switch_requires_superuser(client, demo, role):
    user = CustomUser.objects.create(
        username="other", employee_id="X", is_demo=role == "Demo manager", is_first_login=False,
    )
    user.groups.add(Group.objects.create(name="Manager" if user.is_demo else role))
    client.force_login(user)
    assert b"workspace-picker" not in client.get("/").content
    for path in ("/workspaces/", "/demo/", "/demo/tasks/", "/demo/users/", "/demo/dashboard/",
                 "/demo/manager-dashboard/", "/demo/kanban/", f"/demo/tasks/{demo.pk}/"):
        assert client.get(path).status_code == 403
    for path in ("/demo/tasks/create/", f"/demo/tasks/{demo.pk}/delete/",
                 f"/demo/tasks/{demo.pk}/", f"/demo/tasks/{demo.pk}/status/htmx/"):
        assert client.post(path, {"text": "Forbidden", "status": "done", "expected_revision": 0}).status_code == 403
    demo.refresh_from_db()
    assert demo.status == "todo" and not Comment.objects.exists()


def test_combined_summary_read_only(client, admin, demo):
    Task.objects.create(title="Real work", status="in_progress")
    page = client.get("/workspaces/")
    rows = {row["label"]: row for row in page.context["rows"]}
    assert rows["Tasks"] == dict(label="Tasks", real=1, demo=1, total=2)
    assert rows["People"]["total"] == 1 and rows["To do"]["demo"] == 1
    assert rows["In progress"]["real"] == 1
    assert b"Real work" not in page.content and b"Demo task" not in page.content
    assert b"Create task" not in page.content and b"Read only" in page.content
    assert client.post("/workspaces/", {"status": "done"}).status_code == 405
    assert client.get("/workspaces/tasks/create/").status_code == 404
    assert client.get("/demo/pending-requests/").status_code == 404


def test_scoped_create_keeps_form_workspace_across_tabs(client, admin, demo):
    real = CustomUser.objects.create(username="real", employee_id="E", is_first_login=False)
    form = client.get("/demo/tasks/create/").context["form"]
    assert list(form.fields["assigned_to"].queryset) == [demo.assigned_to]
    client.get("/tasks/create/")
    data = {"title": "Test save", "status": "todo", "submission_key": form["submission_key"].value()}
    rejected = client.post("/demo/tasks/create/", {**data, "assigned_to": real.pk})
    assert rejected.context["form"].errors.get("assigned_to")
    assert client.post("/demo/tasks/create/", data).url == "/demo/tasks/"
    saved = Task.objects.get(title="Test save")
    assert saved.is_demo and saved.assigned_to == demo.assigned_to and saved.priority == "Medium"
    assert client.post("/tasks/create/", {**data, "submission_key": uuid4(), "title": "Live"}).url == "/tasks/"
    assert Task.objects.get(title="Live").assigned_to == real


def test_comments_status_and_direct_urls(client, admin, demo):
    real = Task.objects.create(title="Live")
    for prefix, task in (("", demo), ("/demo", real)):
        url = f"{prefix}/tasks/{task.pk}/"
        assert client.get(url).status_code == 404
        for suffix in ("", "edit/", "update/", "status/htmx/", "delete/"):
            assert client.post(url + suffix, {"text": "Wrong scope"}).status_code == 404
    path = f"/demo/tasks/{demo.pk}/"
    assert client.post(path, {"text": "Checked", "submission_key": uuid4()}).url == path + "#comments"
    comment = Comment.objects.get()
    assert comment.author == admin and comment.author_label == "Workspace administrator"
    assert client.post(path + "status/htmx/", {"status": "in_progress", "expected_revision": 0}).status_code == 200
    demo.refresh_from_db()
    response = client.post(path + "status/htmx/", {"status": "done", "expected_revision": demo.revision})
    assert response.status_code == 200 and path.encode() in response.content
    demo.refresh_from_db()
    real.refresh_from_db()
    assert demo.status == "done" and real.status == "todo"
    token = client.get(path + "delete/").context["review_token"]
    assert client.post(path + "delete/", {
        "expected_revision": demo.revision, "post": "yes", "review_token": token,
    }).url == "/demo/tasks/"
    assert Task.objects.get() == real


def test_demo_csrf_and_login(client, admin, demo):
    browser = Client(enforce_csrf_checks=True)
    assert browser.get("/demo/").status_code == 302
    browser.force_login(admin)
    assert browser.post(f"/demo/tasks/{demo.pk}/delete/").status_code == 403
    assert Task.objects.filter(pk=demo.pk).exists()
