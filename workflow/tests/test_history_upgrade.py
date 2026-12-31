"""Exercise the previous migration with its historical ORM on the pytest database."""
import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone


@pytest.mark.django_db(transaction=True)
def test_history_upgrade():
    before = [("workflow", "0007_deletedsubmission_task_revision")]
    executor = MigrationExecutor(connection)
    latest = executor.loader.graph.leaf_nodes()
    try:
        executor.migrate(before)
        apps = executor.loader.project_state(before).apps
        User = apps.get_model("accounts", "CustomUser")
        Task = apps.get_model("workflow", "Task")
        demo = User.objects.create(username="demo.test", employee_id="DEMO-001", is_demo=True,
                                   password="!unusable", is_first_login=True)
        real = User.objects.create(username="real", employee_id="R", is_first_login=True)
        stamp = timezone.now()
        Task.objects.create(title="Legacy", assigned_to=real, status="done", completed_at=stamp,
                            was_on_time=False, due_date=timezone.localdate(), revision=4)
        Task.objects.create(title="Undated", status="done", completed_at=stamp, was_on_time=True)
        Task.objects.create(title="Open", is_demo=True, assigned_to=demo)
    finally:
        MigrationExecutor(connection).migrate(latest)

    from accounts.models import CustomUser
    from accounts.permissions import assignment_candidates
    from workflow.models import Task, TaskEvent

    assert CustomUser.objects.get(pk=demo.pk).is_first_login
    assert assignment_candidates(demo=True).get().pk == demo.pk
    assert CustomUser.objects.get(pk=real.pk).is_first_login
    assert not Task.objects.filter(original_deadline_known=True).exists()
    assert TaskEvent.objects.count() == 2
    task = Task.objects.get(title="Legacy")
    assert task.discussion_revision == 0
    assert (task.revision, task.completed_at, task.was_on_time) == (4, stamp, False)
    event = task.events.get()
    assert event.previous_owner_label == event.reason == ""
    assert (event.owner_label, event.actor_label, event.occurred_at) == ("", "", stamp)
    assert Task.objects.get(title="Undated").was_on_time is None
    assert Task.objects.get(title="Open").assigned_to_id == demo.pk
