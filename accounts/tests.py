from unittest.mock import patch

import pytest
from django.test import Client
from django.contrib.auth.models import Group
from django.urls import reverse

from accounts.models import CustomUser, SignupRequest
from accounts.permissions import assignment_candidates
from workflow.models import Task

pytestmark = pytest.mark.django_db
PASSWORD = "Initial-Test-947!c"


@pytest.fixture
def user():
    return CustomUser.objects.create_user(
        username="alice", employee_id="A1", name="Alice",
        password=PASSWORD, is_first_login=False,
    )


@pytest.fixture
def admin(client):
    admin = CustomUser.objects.create_superuser(
        username="root", employee_id="S1", name="Root", is_first_login=False,
    )
    client.force_login(admin)
    return admin


def test_first_login_is_required(client, user):
    user.is_first_login = True
    user.save()
    response = client.post("/login/", {"username": user.username, "password": PASSWORD})
    assert response.url == "/change-password/"
    for path in ["/", "/tasks/", "/admin/", "/profile/"]:
        assert client.get(path).url == "/change-password/"
    assert client.post("/profile/edit/", {"name": "Changed"}).url == "/change-password/"
    user.refresh_from_db()
    assert user.name == "Alice"
    response = client.post("/change-password/", {"new_password1": "12345678", "new_password2": "12345678"})
    assert response.status_code == 200
    user.refresh_from_db()
    assert user.is_first_login
    assert client.post("/change-password/", {
        "new_password1": PASSWORD, "new_password2": PASSWORD,
    }).status_code == 200
    new = "Changed-940!password"
    response = client.post("/change-password/", {"new_password1": new, "new_password2": new})
    assert response.url == "/profile/"
    user.refresh_from_db()
    assert user.check_password(new) and not user.is_first_login
    assert client.get("/tasks/").status_code == 200


def test_initial_logout(client, user):
    user.is_first_login = True
    user.save()
    client.force_login(user)
    assert client.post("/logout/").url == "/login/"
    assert "_auth_user_id" not in client.session


def test_normal_password_change(client, user):
    client.force_login(user)
    new = "Revised-Test-547!a"
    data = {"new_password1": new, "new_password2": new}
    assert client.post("/change-password/", data).status_code == 200
    assert client.post("/change-password/", {**data, "old_password": PASSWORD}).url == "/profile/"
    user.refresh_from_db()
    assert user.check_password(new)


def test_change_password_form_includes_csrf_token(user):
    user.is_first_login = True
    user.save(update_fields=["is_first_login"])
    csrf_client = Client(enforce_csrf_checks=True)
    csrf_client.force_login(user)

    response = csrf_client.get("/change-password/")
    assert response.status_code == 200
    assert b'name="csrfmiddlewaretoken"' in response.content

    new = "Changed-940!password"
    response = csrf_client.post("/change-password/", {
        "csrfmiddlewaretoken": response.cookies["csrftoken"].value,
        "new_password1": new,
        "new_password2": new,
    })
    assert response.url == "/profile/"


def test_approval_validation_and_duplicate(client, admin):
    req = SignupRequest.objects.create(employee_id="E1", name="Test")
    url = reverse("create_user_from_request", args=[req.pk])
    data = {"username": "test", "password": PASSWORD, "role": "Manager"}
    for invalid in [{"role": "Admin"}, {"role": "other"}, {"password": "12345678"}, {"username": "bad name"}]:
        response = client.post(url, {**data, **invalid})
        assert response.status_code == 200 and response.context["form"].errors
        assert not CustomUser.objects.filter(employee_id="E1").exists()
    assert client.post(url, data).url == "/pending-requests/"
    assert client.post(url, data).status_code == 404
    account = CustomUser.objects.get(employee_id="E1")
    assert account.groups.get().name == "Manager"
    assert account.check_password(PASSWORD) and account.is_first_login


def test_approval_rolls_back(client, admin):
    req = SignupRequest.objects.create(employee_id="E2", name="Test")
    with patch.object(SignupRequest, "delete", side_effect=RuntimeError), pytest.raises(RuntimeError):
        client.post(reverse("create_user_from_request", args=[req.pk]),
                    {"username": "test", "password": PASSWORD, "role": "Member"})
    assert SignupRequest.objects.filter(pk=req.pk).exists()
    assert not CustomUser.objects.filter(employee_id="E2").exists()


def test_employee_fields(client, admin):
    assert {"employee_id", "name"} <= set(CustomUser.REQUIRED_FIELDS)
    response = client.get(reverse("admin:accounts_customuser_add"))
    assert {"employee_id", "name"} <= response.context["adminform"].form.fields.keys()


@pytest.mark.parametrize("groups,superuser,owner,allowed,eligible", [
    (["Member"], False, False, False, True),
    (["Admin"], False, False, False, False),
    (["Member"], False, True, True, True),
    (["Manager"], False, False, True, True),
    (["Admin", "Manager"], False, False, True, False),
    ([], True, False, True, False),
])
def test_task_roles(client, groups, superuser, owner, allowed, eligible):
    account = CustomUser.objects.create(username="viewer", employee_id="V1",
                                        is_superuser=superuser, is_first_login=False)
    account.groups.set([Group.objects.create(name=name) for name in groups])
    other = CustomUser.objects.create(username="other", employee_id="O1", is_first_login=False)
    task = Task.objects.create(title="Restricted task", assigned_to=account if owner else other)
    client.force_login(account)
    manager = superuser or "Manager" in groups
    for path in ["/users/", "/tasks/create/", "/manager-dashboard/", f"/tasks/{task.pk}/edit/"]:
        assert client.get(path).status_code == (200 if manager else 403)
    assert client.get("/pending-requests/").status_code == (200 if superuser else 403)
    if not manager:
        client.post(reverse("delete_task", args=[task.pk]))
        assert Task.objects.filter(pk=task.pk).exists()
    for path in ["/tasks/", "/kanban/"]:
        content = client.get(path).content
        assert (b"Restricted task" in content) == allowed
        assert (b"/tasks/create/" in content) == manager
    url = reverse("task_detail", args=[task.pk])
    detail = client.get(url)
    assert detail.status_code == (200 if allowed else 404)
    assert (b"Update Status" in detail.content) == allowed
    assert client.post(url, {"text": "hello"}).status_code == (302 if allowed else 404)
    assert task.comments.count() == int(allowed)
    response = client.post(reverse("update_task_status_htmx", args=[task.pk]), {"status": "done", "expected_revision": task.revision})
    assert response.status_code == (200 if allowed else 404)
    assert (b"Restricted task" in response.content) == allowed
    if not allowed:
        assert client.post(reverse("update_task_status", args=[task.pk]), {"status": "done", "expected_revision": task.revision}).status_code == 404
    task.refresh_from_db()
    assert (task.status == "done") == allowed
    assert assignment_candidates().filter(pk=account.pk).exists() == eligible
    account.is_active = False
    account.save()
    assert not assignment_candidates().filter(pk=account.pk).exists()
