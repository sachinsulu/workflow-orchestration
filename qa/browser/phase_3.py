"""Local smoke test. Requires Playwright for Python and installed Chrome."""
import os
import secrets
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Thread
from unittest.mock import patch
from wsgiref.simple_server import make_server

import django
from django.conf import settings
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def exercise(base, password):
    from workflow.models import Task

    def read_tasks():
        from django.db import connections
        try:
            return list(Task.objects.select_related("assigned_to"))
        finally:
            connections.close_all()

    # Playwright runs an event loop on the calling thread. Keep ORM queries separate.
    with ThreadPoolExecutor(max_workers=1) as db, sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page()
        page.set_default_timeout(8000)
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(base + "/") else r.abort())
        page.goto(base + "/login/")
        page.fill("[name=username]", "reviewer")
        page.fill("[name=password]", password)
        page.click("button[type=submit]")
        page.wait_for_url(base + "/")
        page.goto(base + "/tasks/create/")
        assert page.locator("#id_status").count() == 0
        page.fill("#id_title", "Phase 3 verification")
        submit = page.locator("form:has(#id_title) button[type=submit]")
        with patch("workflow.services.scoring.predict_best_assignee", side_effect=ValueError("simulated")):
            submit.click()
            page.locator('form[data-task-save]').get_by_text("Task changes were not saved.", exact=False).wait_for()
            page.locator('.notice[data-level="error"]').filter(has_text="Task changes were not saved").wait_for()
            assert not page.locator('.notice[data-level="success"]').count()
            assert not db.submit(read_tasks).result()
        print("PASS: failed submission rolled back")
        submit.click()
        page.wait_for_url(base + "/tasks/")
        task, = db.submit(read_tasks).result()
        assert task.assigned_to.username == "member"
        page.locator('.notice[data-level="success"]').filter(has_text="assigned to member").wait_for()
        page.locator("tbody").get_by_text("member", exact=True).wait_for()
        print("PASS: retry created one assigned task")
        page.goto(f"{base}/tasks/{task.pk}/update/")
        assert not page.locator('#status option[value="done"]').count()
        page.select_option("#status", "in_progress")
        page.click("form:has(#status) button")
        page.wait_for_url(base + "/tasks/")
        page.goto(f"{base}/tasks/{task.pk}/update/")
        page.select_option("#status", "done")
        page.click("form:has(#status) button")
        page.wait_for_url(base + "/tasks/")
        page.reload()
        assert page.locator("select[name=status]").input_value() == "done"
        task, = db.submit(read_tasks).result()
        assert task.completed_at and task.was_on_time is None
        print("PASS: completion persisted after reload")
        browser.close()


def main():
    sys.modules["celery"] = sys.modules["redis"] = None
    with tempfile.TemporaryDirectory() as tmp:
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3"}
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.DEBUG = False
        settings.LOGGING = {}
        django.setup()
        from django.core.management import call_command
        from django.core.wsgi import get_wsgi_application
        from django.contrib.staticfiles.handlers import StaticFilesHandler
        from django.db import connections
        from accounts.models import CustomUser

        try:
            call_command("migrate", verbosity=0)
            password = secrets.token_urlsafe(24)
            CustomUser.objects.create_superuser(
                username="reviewer", password=password, employee_id="R", is_first_login=False,
            )
            CustomUser.objects.create(username="member", employee_id="M", is_first_login=False)
            with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application())) as server:
                thread = Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    exercise(f"http://127.0.0.1:{server.server_port}", password)
                finally:
                    server.shutdown()
                    thread.join()
        finally:
            connections.close_all()


if __name__ == "__main__":
    main()
