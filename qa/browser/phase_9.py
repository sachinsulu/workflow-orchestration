"""Run with installed Chrome, Python Playwright and local static assets."""
import os
import secrets
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import sys
import tempfile
from pathlib import Path
from threading import Barrier, Thread
from wsgiref.simple_server import make_server

import django
from django.conf import settings
from in_place import in_place
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def login(page, base, username, password):
    page.goto(base + "/login/")
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")


def exercise(base, password):
    with sync_playwright() as playwright, closing(sqlite3.connect(settings.DATABASES["default"]["NAME"])) as lock:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        manager = browser.new_page()
        member = browser.new_page()
        for page in (manager, member):
            page.set_default_timeout(10000)
        login(manager, base, "reviewer", password)
        login(member, base, "member", password)
        manager.goto(base + "/tasks/1/edit/")
        manager.fill("#id_title", "Proposed title")
        member.goto(base + "/tasks/1/update/")
        member.select_option("#status", "done")
        member.locator("form[data-task-save] button").click()
        member.wait_for_url(base + "/tasks/")
        manager.locator("form[data-task-save] button").click()
        expect(manager.locator("main")).to_contain_text("Task changed")
        expect(manager.locator("#id_title")).to_have_value("Proposed title")
        assert lock.execute("SELECT status, completed_at FROM workflow_task WHERE id=1").fetchone()[1]
        print("PASS two sessions, stale title retained and completion preserved")

        def locked_save(page, selector, field, value):
            lock.execute("BEGIN IMMEDIATE")
            try:
                with page.expect_response(lambda r: r.request.method == "POST") as result:
                    page.locator(selector).click()
                assert result.value.status == 503
                expect(page.locator("main")).to_contain_text("Database busy")
                if field:
                    expect(page.locator(field)).to_have_value(value)
            finally:
                lock.rollback()

        manager.goto(base + "/signup/")
        manager.fill("#id_name", "New employee")
        manager.fill("#id_employee_id", "NEW")
        locked_save(manager, "main form button", "#id_employee_id", "NEW")
        manager.locator("main form button").click()
        expect(manager.locator("main")).to_contain_text("Signup request sent")
        assert lock.execute("SELECT COUNT(*) FROM accounts_signuprequest").fetchone() == (1,)

        manager.goto(base + "/profile/edit/")
        manager.fill("#id_name", "Reviewer Name")
        locked_save(manager, "main form button", "#id_name", "Reviewer Name")
        manager.locator("main form button").click()
        manager.wait_for_url(base + "/profile/")
        expect(manager.locator("main")).to_contain_text("Reviewer Name")

        member.goto(base + "/tasks/1/")
        member.fill("#id_text", "Review complete")
        locked_save(member, "form:has(textarea) button", "#id_text", "Review complete")
        member.locator("form:has(textarea) button").click()
        expect(member.get_by_text("Review complete", exact=True)).to_have_count(1)

        manager.goto(base + "/tasks/1/delete/?q=Original")
        expect(manager.locator("main")).to_contain_text("Comments: 1")
        member.fill("#id_text", "Correction after review")
        member.locator("form:has(textarea) button").click()
        expect(member.get_by_text("Correction after review", exact=True)).to_be_visible()
        with manager.expect_response(lambda r: r.request.method == "POST") as stale:
            manager.get_by_text("Delete permanently", exact=True).click()
        assert stale.value.status == 409
        manager.get_by_text("Review latest changes").click()
        expect(manager.locator("main")).to_contain_text("Comments: 2")
        manager.get_by_text("Cancel", exact=True).click()
        manager.wait_for_url(base + "/tasks/?q=Original")
        expect(manager.locator("tbody")).to_contain_text("Original")
        print("PASS new comment stops deletion and cancel restores filtered list")

        manager.goto(base + "/tasks/?q=Remove")
        manager.locator("tbody summary").press("Enter")
        manager.locator("tbody .delete-task").click()
        expect(manager.get_by_role("heading", name="Review task deletion")).to_be_visible()
        locked_save(manager, "main button[name=post]", None, None)
        assert lock.execute("SELECT COUNT(*) FROM workflow_task WHERE title='Remove'").fetchone() == (1,)
        manager.get_by_text("Retry deletion").click()
        manager.wait_for_url(base + "/tasks/?q=Remove")
        assert lock.execute("SELECT COUNT(*) FROM workflow_task WHERE title='Remove'").fetchone() == (0,)
        print("PASS held locks and retries on signup, profile, comment and delete")

        path = base + "/tasks/?q=Phase%2B9%23&sort=status&page=1"
        manager.goto(path)
        rows = manager.locator("tbody tr")
        expect(rows).to_have_count(25)
        original = rows.first.get_attribute("id")
        with in_place(manager):
            rows.first.locator("select").select_option("in_progress")
        assert manager.url == path
        expect(manager.locator("tbody select").first).to_be_focused()
        ids = rows.evaluate_all("rows => rows.map(r => r.id)")
        assert original not in ids
        manager.reload()
        assert ids == rows.evaluate_all("rows => rows.map(r => r.id)")
        print("PASS filtered page, sorting, focus and membership after inline edit")
        browser.close()


def concurrent_completion(task):
    from django.db import connections
    from workflow.models import Task
    from workflow.services import save_and_score

    barrier = Barrier(2, timeout=10)

    def finish():
        try:
            stale = Task.objects.get(pk=task.pk)
            stale.status = "done"
            barrier.wait()
            save_and_score(stale, fields={"status"})
            return stale.completed_at
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(finish) for _ in range(2)]
        stamps = [future.result() for future in futures]
    task.refresh_from_db()
    assert task.revision == 1 and stamps[0] == stamps[1] == task.completed_at
    print("PASS two concurrent completions shared one timestamp")


def run():
    from django.contrib.auth.models import Group
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from accounts.models import CustomUser
    from workflow.models import Task

    call_command("migrate", verbosity=0)
    password = secrets.token_urlsafe(24)
    user = CustomUser.objects.create_user(
        username="reviewer", password=password, employee_id="M", is_first_login=False, is_staff=True,
    )
    user.groups.add(Group.objects.create(name="Manager"))
    member = CustomUser.objects.create_user(
        username="member", password=password, employee_id="A", is_first_login=False,
    )
    Task.objects.create(title="Original", status="in_progress", assigned_to=member)
    Task.objects.create(title="Remove", assigned_to=user)
    for i in range(28):
        Task.objects.create(title=f"Phase+9# {i}", assigned_to=user)
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application())) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(f"http://127.0.0.1:{server.server_port}", password)
        finally:
            server.shutdown()
            thread.join()
    task = Task.objects.get(title="Original")
    assert task.status == "done" and task.completed_at and task.comments.count() == 2
    concurrent_completion(Task.objects.create(title="Race", status="in_progress", assigned_to=member))


if __name__ == "__main__":
    os.environ["DJANGO_ENV"] = "development"
    with tempfile.TemporaryDirectory() as tmp:
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3", "OPTIONS": {"timeout": 0.25}}
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.DEBUG = False
        settings.LOGGING = {}
        django.setup()
        from django.db import connections
        try:
            run()
        finally:
            connections.close_all()
