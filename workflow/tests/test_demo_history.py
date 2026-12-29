from io import StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone

from accounts.models import CustomUser
from workflow.models import AssignmentObservation, Comment, Task

pytestmark = pytest.mark.django_db


def test_history_is_consistent_and_separate(settings, client):
    settings.ENVIRONMENT = "development"
    call_command("seed_demo_history", count=24)
    call_command("seed_demo_history", count=24)
    assert CustomUser.objects.count() == 8
    assert Task.objects.filter(is_demo=True).count() == 24
    assert all(not user.has_usable_password() for user in CustomUser.objects.all())
    now = timezone.now()
    for task in Task.objects.all():
        assert task.assigned_to.date_joined < task.created_at <= now
        if task.status == "done":
            assert task.created_at <= task.completed_at <= now
            assert task.was_on_time == (timezone.localdate(task.completed_at) <= task.due_date if task.due_date else None)
        else:
            assert task.completed_at is task.was_on_time is None
    for comment in Comment.objects.select_related("task"):
        assert comment.task.created_at <= comment.created_at <= (comment.task.completed_at or now)
    records = AssignmentObservation.objects.all()
    assert records.exists()
    for record in records.select_related("task"):
        assert record.task.due_date and record.recorded_at == record.task.created_at
    normal, demo = StringIO(), StringIO()
    call_command("assignment_report", stdout=normal)
    call_command("assignment_report", demo=True, stdout=demo)
    assert "Observations: 0" in normal.getvalue()
    assert f"Observations: {records.count()}," in demo.getvalue()
    manager = CustomUser.objects.get(username="demo.manager")
    manager.is_first_login = False
    manager.save()
    client.force_login(manager)
    assert b"24 synthetic demo tasks" in client.get("/manager-dashboard/").content
    completed = Task.objects.filter(status="done").first()
    assert b"Completed " in client.get(f"/tasks/{completed.pk}/").content


def test_refuses_production_and_existing_work(settings):
    settings.ENVIRONMENT = "production"
    with pytest.raises(CommandError):
        call_command("seed_demo_history")
    settings.ENVIRONMENT = "development"
    task = Task.objects.create(title="Keep")
    with pytest.raises(CommandError):
        call_command("seed_demo_history")
    assert Task.objects.get() == task
    assert not CustomUser.objects.exists()


def test_seed_failure_rolls_back(settings):
    settings.ENVIRONMENT = "development"
    with patch("workflow.management.commands.seed_demo_history.save_and_score", side_effect=RuntimeError):
        with pytest.raises(RuntimeError):
            call_command("seed_demo_history", count=1)
    assert not Task.objects.exists()
    assert not CustomUser.objects.exists()
