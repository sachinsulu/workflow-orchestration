from uuid import uuid4

import pytest
from django.contrib.auth.models import Group
from django.urls import reverse

from accounts.models import CustomUser
from accounts.permissions import assignment_candidates
from workflow.models import Task

pytestmark = pytest.mark.django_db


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
    assert client.post(url, {"text": "hello", "submission_key": uuid4()}).status_code == (302 if allowed else 404)
    assert task.comments.count() == int(allowed)
    response = client.post(reverse("update_task_status_htmx", args=[task.pk]), {"status": "in_progress", "expected_revision": task.revision})
    assert response.status_code == (200 if allowed else 404)
    assert (b"Restricted task" in response.content) == allowed
    if not allowed:
        assert client.post(reverse("update_task_status", args=[task.pk]), {"status": "in_progress", "expected_revision": task.revision}).status_code == 404
    task.refresh_from_db()
    assert (task.status == "in_progress") == allowed
    assert assignment_candidates().filter(pk=account.pk).exists() == eligible
    account.is_active = False
    account.save()
    assert not assignment_candidates().filter(pk=account.pk).exists()
