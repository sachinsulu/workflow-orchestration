"""Measure authenticated GETs against disposable SQLite fixtures."""
import os
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from statistics import median
from time import perf_counter

import django
from django.conf import settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "myproject.settings"


def run():
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    from django.db import connection
    from django.test import Client
    from django.utils import timezone

    from accounts.models import CustomUser
    from workflow.models import Task

    call_command("migrate", verbosity=0)
    manager = CustomUser.objects.create(username="manager", employee_id="M", is_first_login=False)
    manager.groups.add(Group.objects.create(name="Manager"))
    members = Group.objects.create(name="Member")
    client = Client()
    client.force_login(manager)
    print("tasks,users,path,queries,median_ms,html_bytes")

    def measure(path):
        durations = []
        statements = []

        def record(execute, sql, params, many, context):
            statements.append(sql)
            return execute(sql, params, many, context)

        client.get(path)
        for _ in range(7):
            statements.clear()
            with connection.execute_wrapper(record):
                start = perf_counter()
                response = client.get(path)
                durations.append((perf_counter() - start) * 1000)
            assert response.status_code == 200
        print(Task.objects.count(), CustomUser.objects.count(), path, len(statements),
              round(median(durations), 2), len(response.content), sep=",", flush=True)

    def add_tasks(start, stop):
        now = timezone.now()
        Task.objects.bulk_create([
            Task(title=f"Work item {i}", description="Review account changes. " * 6,
                 assigned_to=users[i % len(users)], auto_assign_pending=False,
                 status=("todo" if i % 2 else "in_progress") if i < 18 else "done",
                 completed_at=None if i < 18 else now - timedelta(minutes=i),
                 was_on_time=None if i < 18 else bool(i % 5),
                 priority=("High", "Medium", "Low")[i % 3],
                 due_date=timezone.localdate() + timedelta(days=i % 8), is_demo=True)
            for i in range(start, stop)
        ])

    users = [manager]
    add_tasks(0, 1)
    measure("/tasks/")
    measure("/users/")
    for i in range(1, 25):
        member = CustomUser.objects.create(username=f"member{i}", employee_id=str(i))
        member.groups.add(members)
        users.append(member)
    add_tasks(1, 25)
    measure("/tasks/")
    measure("/users/")
    add_tasks(25, 420)
    for path in ("/tasks/", "/dashboard/", "/manager-dashboard/", "/kanban/"):
        measure(path)
    add_tasks(420, 5000)
    history = Task.objects.filter(status="done").order_by("-completed_at", "-pk")[:25]
    print("Completed history plan:", history.explain(), sep="\n")
    print("Open work plan:", Task.objects.filter(status__in=["todo", "in_progress"]).order_by().explain(), sep="\n")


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
