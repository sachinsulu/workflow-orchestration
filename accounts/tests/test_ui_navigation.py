from html import unescape
from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.template.loader import render_to_string

from accounts.models import CustomUser, SignupRequest
from workflow.models import Task
from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("target, expected", [
    ("/tasks/?sort=status", "/tasks/?sort=status"),
    ("https://outside.example/", "/"),
    ("//outside.example/", "/"),
])
def test_login_returns_only_to_local_paths(client, user, target, expected):
    response = client.post("/login/?next=" + target, {"username": user.username, "password": PASSWORD})
    assert response.url == expected


def test_setup_hides_unavailable_links_and_keeps_destination(client, user):
    user.is_first_login = True
    user.save()
    response = client.post("/login/?next=/tasks/", {"username": user.username, "password": PASSWORD})
    assert response.url == "/change-password/"
    page = client.get(response.url)
    assert b'href="/tasks/"' not in page.content and b'aria-label="Log out"' in page.content
    password = "Updated-639!sample"
    assert client.post(response.url, {"new_password1": password, "new_password2": password}).url == "/tasks/"


def test_directory_search_and_eligibility(client, admin, user):
    user.groups.add(Group.objects.create(name="Admin"))
    CustomUser.objects.create(username="unrelated", name="Other", employee_id="X2")
    page = client.get("/users/?q=A1")
    assert b"Admin role excluded" in page.content and b"Other" not in page.content
    assert client.get("/users/?q=alice").context["users"].paginator.count == 1
    assert client.get("/users/?q=absent").context["users"].paginator.count == 0


def test_requests_keep_search_and_clamp_after_review(client, admin):
    SignupRequest.objects.bulk_create([SignupRequest(name="Sample", employee_id=f"A{i}") for i in range(27)])
    SignupRequest.objects.create(name="Other", employee_id="B")
    query = "?q=Sample&page=2"
    last = list(client.get("/pending-requests/" + query).context["requests"])
    assert len(last) == 2
    response = client.post(f"/create-user/{last[0].pk}/" + query, {
        "username": "fresh", "password": PASSWORD, "role": "Member",
    })
    assert response.url == "/pending-requests/" + query
    result = client.post(f"/delete-signup-request/{last[1].pk}/" + query)
    assert result.url == "/pending-requests/?q=Sample&page=1"


def test_board_return_after_comment_and_status(client, admin, user):
    task = Task.objects.create(title="Navigation", assigned_to=user)
    detail = f"/tasks/{task.pk}/"
    query = "?source=board&done_page=2&lane=todo"
    board = "/kanban/?done_page=2#lane-todo"
    for path in (detail, detail + "edit/", detail + "update/"):
        assert board in unescape(client.get(path + query).content.decode())
    response = client.post(detail + query, {"text": "Checked", "submission_key": uuid4()})
    assert response.url == detail + query + "#comments"
    result = client.post(detail + "update/" + query, {"expected_revision": task.revision, "status": "in_progress"})
    assert result.url == board
    assert 'href="/"' in unescape(client.get(detail + "?source=home").content.decode())
    assert b'href="/kanban/"' in client.get(detail + "?source=board&lane=//outside.example").content


def test_signup_confirmation_and_error_pages(client, settings):
    response = client.post("/signup/", {"name": "New person", "employee_id": "T45"}, follow=True)
    assert b"Request pending" in response.content and b"Request account" not in response.content
    settings.DEBUG = False
    assert b"Return home" in client.get("/not-a-route/").content
    assert "Return home" in render_to_string("500.html")
