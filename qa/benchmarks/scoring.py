"""Run from the project root. All writes go to a temporary SQLite file."""
import os
import sys
import tempfile
from uuid import uuid4
from datetime import timedelta
from pathlib import Path
from statistics import median
from time import perf_counter

import django
from django.conf import settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def run():
    from django.core.management import call_command
    from django.db import connection, transaction
    from django.test import Client
    from django.utils import timezone

    from accounts.models import CustomUser
    from workflow.ml import inference
    from workflow.models import Task
    from workflow.services import assign_task_and_set_priority, recalculate_task_priority

    assert inference.ML_AVAILABLE and inference.ASSIGNMENT_ML_AVAILABLE
    call_command("migrate", verbosity=0)
    root = CustomUser.objects.create(username="root", employee_id="root", is_superuser=True, is_first_login=False)
    client = Client()
    client.force_login(root)
    due = timezone.localdate() + timedelta(days=2)
    http = "--http" in sys.argv
    print("candidates,create_median_ms,create_max_ms,update_median_ms,update_max_ms,create_sql")
    previous = 0
    for n in (10, 50, 100, 500):
        users = CustomUser.objects.bulk_create([
            CustomUser(username=f"user{i}", employee_id=str(i)) for i in range(previous, n)
        ])
        Task.objects.bulk_create([
            Task(title="Existing", assigned_to=user, auto_assign_pending=False)
            for i, user in enumerate(users, previous) for _ in range(i % 12)
        ])
        previous = n
        creates, updates = [], []
        for sample in range(11):
            sql = []

            def count_queries(execute, statement, params, many, context):
                sql.append(statement)
                return execute(statement, params, many, context)

            with connection.execute_wrapper(count_queries):
                start = perf_counter()
                if http:
                    response = client.post("/tasks/create/", {
                        "submission_key": uuid4(), "title": "Benchmark", "status": "todo", "due_date": due.isoformat(),
                    })
                    assert response.status_code == 302
                else:
                    with transaction.atomic():
                        task = Task.objects.create(title="Benchmark", due_date=due)
                        assign_task_and_set_priority(task)
                created = perf_counter() - start
            task = Task.objects.get(title="Benchmark")
            assert task.assigned_to_id and not task.auto_assign_pending
            start = perf_counter()
            if http:
                response = client.post(f"/tasks/{task.pk}/update/", {"status": "in_progress", "expected_revision": task.revision})
                assert response.status_code == 302
            else:
                with transaction.atomic():
                    task.status = "in_progress"
                    task.save(update_fields=["status"])
                    recalculate_task_priority(task)
            updated = perf_counter() - start
            task.refresh_from_db()
            assert task.status == "in_progress"
            task.delete()
            if sample:
                creates.append(created * 1000)
                updates.append(updated * 1000)
        print(n, *(round(x, 2) for x in (median(creates), max(creates), median(updates), max(updates))),
              len(sql), sep=",", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3"}
        settings.ALLOWED_HOSTS = ["testserver"]
        settings.DEBUG = False
        settings.LOGGING = {}
        django.setup()
        from django.db import connections
        try:
            run()
        finally:
            connections.close_all()
