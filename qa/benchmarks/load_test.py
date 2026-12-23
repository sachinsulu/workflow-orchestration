"""Synchronized request bursts against an isolated SQLite file. Run from the repo root."""
import argparse
import csv
import logging
import os
import secrets
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from uuid import uuid4
from datetime import timedelta
from pathlib import Path
from threading import Barrier, Lock, local
from time import perf_counter

import django
from django.conf import settings

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"
os.environ["DJANGO_ENV"] = "development"
os.environ["SECRET_KEY"] = secrets.token_urlsafe(64)
os.environ["DATABASE_URL"] = ""
errors = local()


class RequestErrors(logging.Handler):
    def emit(self, record):
        if record.getMessage().startswith("SQLite lock during task"):
            errors.kind = "locked"
        if record.exc_info:
            exc = record.exc_info[1]
            errors.kind = "locked" if "database is locked" in str(exc) else type(exc).__name__


class FirstWrite:
    """Elapsed SQL time includes SQLite lock waits and thread scheduling."""
    ms = None

    def __call__(self, execute, sql, params, many, context):
        if self.ms is not None or not sql.startswith(('INSERT INTO "workflow_task"', 'UPDATE "workflow_task"')):
            return execute(sql, params, many, context)
        start = perf_counter()
        try:
            return execute(sql, params, many, context)
        finally:
            self.ms = round((perf_counter() - start) * 1000, 2)


def run(users, candidates, serial, trace):
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    from django.db import connections
    from django.test import Client, RequestFactory
    from django.test.client import ClientHandler
    from django.utils import timezone
    from accounts.models import CustomUser
    from accounts.permissions import assignment_candidates
    from workflow.ml import inference
    from workflow.models import Task, AssignmentObservation

    call_command("migrate", verbosity=0)
    assert not inference.model_warnings()
    for name in ("django.request", "workflow.services"):
        logger = logging.getLogger(name)
        logger.setLevel(logging.WARNING)
        logger.handlers = [RequestErrors()]
        logger.propagate = False

    due = timezone.localdate() + timedelta(days=2)
    people = CustomUser.objects.bulk_create([
        CustomUser(username=f"user{i}", employee_id=str(i), is_first_login=False)
        for i in range(candidates)
    ])
    managers = Group.objects.create(name="Manager")
    managers.user_set.add(*(user for i, user in enumerate(people) if i % 10 in (0, 1, 5)))
    assert assignment_candidates().count() == candidates
    tasks = Task.objects.bulk_create([
        Task(title=f"Assigned {i}", assigned_to=user, auto_assign_pending=False, due_date=due)
        for i, user in enumerate(people)
    ])
    Task.objects.bulk_create([
        Task(title="Backlog", assigned_to=user, auto_assign_pending=False, due_date=due)
        for i, user in enumerate(people) for _ in range(i % 12)
    ])
    print(f"{users=} {candidates=} {serial=} tasks={Task.objects.count()}", flush=True)
    roles = ("create", "create", "update", "update", "update", "analytics",
             "dashboard", "dashboard", "dashboard", "dashboard")
    clients = []
    for person in people[:users]:
        client = Client()
        client.force_login(person)
        factory = RequestFactory()
        factory.cookies.update(client.cookies)
        factory.cookies["csrftoken"] = secrets.token_hex(16)
        clients.append(factory)

    # One shared middleware stack, separate sessions and thread-local DB connections.
    handler = ClientHandler(enforce_csrf_checks=True)
    for path in ("/dashboard/", "/manager-dashboard/"):
        assert handler(clients[0].get(path).environ).status_code == 200
    writer = Lock()
    rows = []
    with ThreadPoolExecutor(max_workers=users) as pool:
        for wave, status in enumerate(("in_progress", "done", "todo"), 1):
            barrier = Barrier(users, timeout=60)
            revisions = dict(Task.objects.values_list('pk', 'revision'))
            previous = dict(Task.objects.values_list("pk", "status"))

            def request(i):
                factory = clients[i]
                op = roles[i % 10]
                payload = {"csrfmiddlewaretoken": factory.cookies["csrftoken"].value}
                if op == "create":
                    payload.update(submission_key=str(uuid4()), title=f"New {wave}-{i}", due_date=due.isoformat(), status="todo")
                    req = factory.post("/tasks/create/", payload)
                elif op == "update":
                    payload.update(status=status, expected_revision=revisions[tasks[i].pk])
                    req = factory.post(f"/tasks/{tasks[i].pk}/update/", payload)
                else:
                    req = factory.get("/manager-dashboard/" if op == "analytics" else "/dashboard/")
                errors.kind = ""
                write = op in ("create", "update")
                timer = FirstWrite()
                monitor = connections["default"].execute_wrapper(timer) if trace and write else nullcontext()
                barrier.wait()
                start = perf_counter()
                try:
                    with monitor, writer if serial and write else nullcontext():
                        entered = perf_counter()
                        response = handler(req.environ)
                    elapsed = perf_counter() - start
                    ok = (response.status_code == 302 and response.url == "/tasks/") if write else (
                        response.status_code == 200)
                    return dict(users=users, candidates=candidates, serial=int(serial), wave=wave,
                                actor=i, op=op, code=response.status_code, ok=int(ok),
                                error=errors.kind or ("" if ok else "unexpected"),
                                ms=round(elapsed * 1000, 2), queue_ms=round((entered - start) * 1000, 2),
                                **({"first_write_ms": timer.ms} if trace else {}))
                finally:
                    connections.close_all()

            batch = list(pool.map(request, range(users)))
            created = {t.title: t for t in Task.objects.filter(title__startswith=f"New {wave}-")}
            assert len(created) == sum(r["ok"] for r in batch if r["op"] == "create")
            for row in batch:
                i = row["actor"]
                if row["op"] == "create" and row["ok"]:
                    task = created[f"New {wave}-{i}"]
                    assert task.assigned_to_id and not task.auto_assign_pending
                    assert task.priority in dict(Task.PRIORITY_CHOICES)
                    assert AssignmentObservation.objects.filter(task=task).exists()
                elif row["op"] == "update":
                    task = Task.objects.get(pk=tasks[i].pk)
                    assert task.status == (status if row["ok"] else previous[task.pk])
                    assert task.assigned_to_id == people[i].pk
                    assert bool(task.completed_at) == (task.status == "done")
            assert not inference.model_warnings()
            rows.extend(batch)
            print(f"wave {wave}: {sum(r['ok'] for r in batch)}/{users} OK, "
                  f"{sum(r['error']=='locked' for r in batch)} locked", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("users", type=int, choices=(10, 50, 100, 200))
    parser.add_argument("--serial", action="store_true", help="Queue writes outside Django as a control")
    parser.add_argument("--trace", action="store_true", help="Time the first task SQL write per request")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "results")
    args = parser.parse_args()
    candidates = {10: 50, 50: 100, 100: 500, 200: 500}[args.users]
    with tempfile.TemporaryDirectory() as tmp:
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "load.sqlite3"}
        settings.ALLOWED_HOSTS = ["testserver"]
        settings.LOGGING = {}
        settings.DEBUG = False
        django.setup()
        from django.db import connections
        try:
            rows = run(args.users, candidates, args.serial, args.trace)
        finally:
            connections.close_all()
    label = "serial" if args.serial else "default"
    if args.trace:
        label += "-trace"
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    with (output / f"{label}-{args.users}.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
