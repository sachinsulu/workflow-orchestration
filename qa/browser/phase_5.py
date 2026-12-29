"""Run with installed Chrome, Python Playwright and local static assets."""
import os
import secrets
import sys
import tempfile
from pathlib import Path
from threading import Thread
from wsgiref.simple_server import make_server

import django
from django.conf import settings
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def drag(page, source, target):
    card = page.locator(source).first
    start = card.bounding_box()
    end = page.locator(target).bounding_box()
    x, y = start["x"] + 10, start["y"] + 15
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 15, y + 5, steps=5)
    with page.expect_response(lambda res: res.url.endswith("/status/htmx/")) as update:
        page.mouse.move(end["x"] + 70, end["y"] + 30, steps=30)
        page.mouse.move(end["x"] + 80, end["y"] + 35)
        page.mouse.up()
    assert update.value.status == 200


def exercise(base, password):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(10000)
        page.goto(base + "/login/")
        page.fill("[name=username]", "reviewer")
        page.fill("[name=password]", password)
        page.click("button[type=submit]")
        page.wait_for_url(base + "/")
        page.goto(base + "/kanban/")
        expect(page.locator("#done .task-card")).to_have_count(25)
        expect(page.locator("#done-count")).to_have_text("26")
        page.get_by_text("Older", exact=True).click()
        expect(page.locator("#done .task-card")).to_have_count(1)
        expect(page.locator("#todo .task-card")).to_have_count(1)
        page.get_by_text("Newer", exact=True).click()
        expect(page.locator("#done .task-card")).to_have_count(25)
        print("PASS: older and newer history pages, all open work visible")
        assert page.evaluate("typeof Sortable") == "function"
        with page.expect_navigation():
            drag(page, "#todo .task-card", "#in_progress")
        drag(page, "#in_progress .task-card", "#done")
        expect(page.locator("#done-count")).to_have_text("27")
        expect(page.locator("#done .task-card")).to_have_count(25)
        expect(page.locator("#done .task-card").first).to_contain_text("Pending review")
        drag(page, "#done .task-card", "#todo")
        expect(page.locator("#done-count")).to_have_text("26")
        page.reload()
        expect(page.locator("#todo .task-card")).to_contain_text("Pending review")
        with page.expect_navigation():
            drag(page, "#todo .task-card", "#in_progress")
        print("PASS: drag to Done and reopen with paginated history")
        page.goto(base + "/tasks/")
        row = page.locator("tr", has_text="Pending review")
        with page.expect_navigation(), page.expect_response(lambda res: res.url.endswith("/update/")) as update:
            row.locator("select").select_option("todo")
        assert update.value.status == 200
        expect(row.locator("select")).to_be_focused()
        expect(page.locator('.notice[data-level="success"]')).to_contain_text("Task moved to To Do.")
        page.reload()
        expect(row.locator("select")).to_have_value("todo")
        expect(page.locator(".notice")).to_have_count(0)
        print("PASS: inline status edit persisted")
        browser.close()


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
        username="reviewer", password=password, employee_id="M", is_first_login=False,
    )
    user.groups.add(Group.objects.create(name="Manager"))
    for i in range(26):
        Task.objects.create(title=f"Finished {i}", status="done", priority="Low", assigned_to=user)
    task = Task.objects.create(title="Pending review", priority="High", assigned_to=user)
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application())) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(f"http://127.0.0.1:{server.server_port}", password)
        finally:
            server.shutdown()
            thread.join()
    task.refresh_from_db()
    assert task.status == "todo" and task.completed_at is None


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3"}
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.DEBUG = False
        settings.LOGGING = {}
        django.setup()
        from django.db import connections
        try:
            run()
        finally:
            connections.close_all()
