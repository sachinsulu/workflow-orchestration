from unittest.mock import patch

import pytest
from django.urls import reverse

from accounts.models import CustomUser, SignupRequest
from .conftest import PASSWORD

pytestmark = pytest.mark.django_db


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
