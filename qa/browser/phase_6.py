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
from in_place import in_place
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


def drag(page):
    card = page.locator("#todo .task-card").first.bounding_box()
    target = page.locator("#in_progress").bounding_box()
    mouse = page.mouse
    mouse.move(card["x"] + 10, card["y"] + 15)
    mouse.down()
    mouse.move(card["x"] + 25, card["y"] + 20, steps=5)
    mouse.move(target["x"] + 70, target["y"] + 30, steps=30)
    mouse.move(target["x"] + 80, target["y"] + 35)
    mouse.up()


def login(page, base, username, password):
    page.goto(base + "/login/")
    page.get_by_label("Username").fill(username)
    page.get_by_label("Password").fill(password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")


def check_width(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), page.url


def preview(page, name):
    if "--screenshots" in sys.argv:
        folder = Path(__file__).resolve().parents[1] / "results"
        folder.mkdir(exist_ok=True, parents=True)
        page.screenshot(path=folder / f"notice-{name}.png", animations="disabled")


def exercise(base, password):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(8000)
        login(page, base, "reviewer", password)
        page.goto(base + "/tasks/")
        page.get_by_label("Search tasks").fill("R&D + C#")
        with in_place(page):
            page.locator("#sort").select_option("status")
        with in_place(page):
            page.get_by_role("link", name="Next").click()
        expect(page.get_by_label("Search tasks")).to_have_value("R&D + C#")
        expect(page.locator("#sort")).to_have_value("status")
        expect(page.locator("tbody tr")).to_have_count(1)
        print("PASS special characters and sorting across pages")
        page.goto(base + "/kanban/")
        expect(page.locator("main .page-title .btn-primary")).to_be_visible()
        pending = []
        pattern = "**/status/htmx/"
        page.route(pattern, lambda route: pending.append(route))
        drag(page)
        expect(page.locator("#move-message")).to_contain_text("Saving")
        expect(page.locator('.notice[data-level="success"]')).to_have_count(0)
        drag(page)
        expect(page.locator("#todo .task-card")).to_have_count(1)
        expect(page.locator("#inprogress-count")).to_have_text("0")
        assert len(pending) == 1
        pending[0].fulfill(status=503, body="Failed")
        expect(page.locator('.notice[data-level="error"]')).to_contain_text("Could not confirm")
        expect(page.locator('.notice[data-level="success"]')).to_have_count(0)
        preview(page, "unconfirmed")
        page.get_by_text("Refresh the board", exact=False).click()
        expect(page.locator("#todo-count")).to_have_text("1")
        page.unroute(pattern)
        drag(page)
        expect(page.locator("#in_progress .task-card")).to_have_count(1)
        success = page.locator('.notice[data-level="success"]')
        expect(success).to_contain_text("Task moved to In Progress.")
        expect(success).to_be_visible()
        button = page.locator("main .page-title .btn-primary").bounding_box()
        toast = success.bounding_box()
        assert toast["y"] + toast["height"] <= button["y"]
        preview(page, "kanban")
        expect(success).to_have_count(0, timeout=6000)
        page.reload()
        expect(success).to_have_count(0)
        expect(page.locator("#in_progress .task-card")).to_have_count(1)
        print("PASS manager delay, repeated drag, 503 recovery, retry and reload")

        mobile = browser.new_page(viewport={"width": 360, "height": 800})
        mobile.set_default_timeout(8000)
        mobile.goto(base + "/signup/")
        mobile.keyboard.press("Tab")
        expect(mobile.locator("#id_name")).to_be_focused()
        mobile.keyboard.type("A")
        mobile.keyboard.press("Tab")
        mobile.keyboard.type("A!")
        mobile.keyboard.press("Enter")
        expect(mobile.locator(".errorlist")).to_have_count(2)
        check_width(mobile)
        login(mobile, base, "member", password)
        mobile.goto(base + "/kanban/")
        check_width(mobile)
        expect(mobile.locator("main .page-title .btn-primary")).to_have_count(0)
        mobile.get_by_role("link", name="Pending review").press("Enter")
        mobile.wait_for_url("**/tasks/*/?source=board*")
        check_width(mobile)
        mobile.get_by_role("link", name="Update Status").press("Enter")
        mobile.locator("#status").select_option("todo")
        mobile.get_by_role("button", name="Update Status").press("Enter")
        mobile.wait_for_url(base + "/kanban/#lane-in_progress")
        expect(mobile.locator('.notice[data-level="success"]')).to_contain_text("Task moved to To Do.")
        check_width(mobile)
        preview(mobile, "mobile")
        mobile.get_by_role("button", name="Dismiss notification").click()
        expect(mobile.locator(".notice")).to_have_count(0)
        mobile.reload()
        check_width(mobile)
        expect(mobile.locator("#todo .task-card")).to_have_count(1)
        mobile.goto(base + "/tasks/")
        expect(mobile.locator("select[name=status]")).to_have_value("todo")
        expect(mobile.get_by_text("Delete")).to_have_count(0)
        print("PASS 360px signup, keyboard navigation, member permissions and persisted status")

        mobile.context.clear_cookies(name="sessionid")
        mobile.locator("select[name=status]").select_option("in_progress")
        mobile.wait_for_url("**/login/**")
        print("PASS expired session on inline update")
        page.reload()
        expect(page.locator("#todo-count")).to_have_text("1")
        page.context.clear_cookies(name="sessionid")
        drag(page)
        page.wait_for_url("**/login/**")
        expect(page.get_by_label("Password")).to_be_visible()
        expect(page.locator('.notice[data-level="success"]')).to_have_count(0)
        print("PASS expired session on drag")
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
    member = CustomUser.objects.create_user(
        username="member", password=password, employee_id="A", is_first_login=False,
    )
    task = Task.objects.create(title="Pending review", priority="High", assigned_to=member)
    for i in range(26):
        Task.objects.create(title=f"R&D + C# {i}", status="done", assigned_to=user)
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
