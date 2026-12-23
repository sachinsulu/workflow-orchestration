"""Compare policies on disposable tasks and forecast errors on independent synthetic labels."""
import os
import sys
from datetime import timedelta
from pathlib import Path

import django
from django.conf import settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def compare():
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    from django.db import connection
    from django.utils import timezone

    from accounts.models import CustomUser
    from scripts.ml.generate_assignment_data import synthetic_data
    from workflow.ml import artifacts, inference
    from workflow.ml.evaluation import compare_penalty, legacy_penalty
    from workflow.models import Task
    from workflow.services import save_and_score

    if connection.settings_dict["NAME"] != ":memory:":
        raise RuntimeError("The comparison requires an isolated in-memory database.")
    call_command("migrate", verbosity=0)
    assert inference.ML_AVAILABLE and inference.ASSIGNMENT_ML_AVAILABLE
    users = []
    for role in ("Manager", "Member"):
        user = CustomUser.objects.create(username=role, employee_id=role)
        user.groups.add(Group.objects.create(name=role))
        users.append(user)

    due = timezone.localdate() + timedelta(days=2)
    priority = inference.predict_task_priority("todo", 2, 0)
    for policy in ("legacy", "balanced"):
        sequence = []
        ids = []
        for _ in range(10):
            task = Task(title="Identical task", due_date=due)
            if policy == "legacy":
                _, scores = inference.predict_best_assignee(users, 2, priority)

                def legacy_score(user):
                    row = scores[user.username]
                    return round(row["success_prob"] * float(legacy_penalty(row["current_workload"])), 3)

                task.assigned_to = max(users, key=legacy_score)
                task.save()
            else:
                save_and_score(task)
            ids.append(task.pk)
            sequence.append(task.assigned_to.username)
        print(policy, sequence)
        Task.objects.filter(pk__in=ids).delete()  # In-memory fixtures only.

    data = synthetic_data(seed=2401, size=10000)
    encoded = inference.le_assign_priority.transform(data["priority"])
    inputs = artifacts.assignment_inputs(data.days_to_due, data.workload, encoded)
    raw = artifacts.probabilities(inference.assignment_model, inputs)
    errors = compare_penalty(data.was_on_time, raw, data.workload)
    print(f"Synthetic n={len(data)} raw Brier={errors[0]:.5f} penalized MSE={errors[1]:.5f}")


if __name__ == "__main__":
    settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    django.setup()
    compare()
