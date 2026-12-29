import pytest
from django.test import Client

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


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
    assert b"Set your password" in response.content
    assert b"Current password" not in response.content
    assert b"Cancel" not in response.content
    assert b'id="id_new_password1_helptext"' in response.content
    assert b"id_new_password2_helptext" not in response.content

    new = "Changed-940!password"
    response = csrf_client.post("/change-password/", {
        "csrfmiddlewaretoken": response.cookies["csrftoken"].value,
        "new_password1": new,
        "new_password2": new,
    })
    assert response.url == "/profile/"
