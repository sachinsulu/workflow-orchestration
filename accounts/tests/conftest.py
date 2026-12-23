import pytest

from accounts.models import CustomUser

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
