"""Run with installed Chrome, Python Playwright and local static assets."""
import os
import secrets
import sqlite3
from contextlib import closing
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


def exercise(base, password):
    with sync_playwright() as playwright, closing(sqlite3.connect(settings.DATABASES["default"]["NAME"])) as lock:
        browser = playwright.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.set_default_timeout(10000)
        login(page, base, "reviewer", password)
        url = base + "/tasks/create/"
        page.goto(url)
        page.fill("#id_title", "Release review")
        form = page.locator("form[data-task-save]")
        submit = form.locator("button")
        key = form.locator("[name=submission_key]").input_value()
        lock.execute("BEGIN IMMEDIATE")
        # Check the second submit synchronously before the first navigation commits.
        with page.expect_response(url) as response:
            state = form.evaluate("""form => {
                form.requestSubmit(form.querySelector('button'));
                const second = new Event('submit', {bubbles: true, cancelable: true});
                return [form.getAttribute('aria-busy'), form.innerText.includes('Saving...'),
                        form.dispatchEvent(second)];
            }""")
            assert state == ["true", True, False]
        assert response.value.status == 503
        expect(form).to_contain_text("Database busy")
        expect(form.locator("#id_title")).to_have_value("Release review")
        expect(form.locator("[name=submission_key]")).to_have_value(key)
        expect(submit).to_be_enabled()
        lock.rollback()
        assert lock.execute("SELECT COUNT(*) FROM workflow_task").fetchone() == (0,)
        print("PASS real SQLite lock, rollback and retained form")

        # Deliver a real POST to Django, then discard its successful response.
        def lose_response(route):
            result = route.fetch(max_redirects=0)
            assert result.status == 302
            route.abort()

        page.route(url, lose_response, times=1)
        lost = form.evaluate("""async form => {
            try {
                await fetch(location.href, {method: 'POST', body: new FormData(form)});
                return false;
            } catch { return true; }
        }""")
        assert lost
        assert lock.execute("SELECT COUNT(*) FROM workflow_task").fetchone() == (1,)
        submit.click()
        page.wait_for_url(base + "/tasks/")
        expect(page.locator("tbody tr")).to_have_count(1)
        expect(page.locator("main")).to_contain_text("already submitted")
        print("PASS lost response and safe resubmission")

        select = page.locator("select[name=status]")
        lock.execute("BEGIN IMMEDIATE")
        select.select_option("in_progress")
        expect(page.locator("tr [role=alert]")).to_contain_text("Database busy")
        expect(page.locator('.notice[data-level="error"]')).to_contain_text("Database busy")
        expect(page.locator('.notice[data-level="success"]')).to_have_count(0)
        expect(select).to_have_value("todo")
        expect(select).to_be_enabled()
        page.wait_for_timeout(4200)
        error = page.locator('.notice[data-level="error"]')
        expect(error).to_be_visible()
        error.get_by_role("button", name="Dismiss notification").press("Enter")
        expect(error).to_have_count(0)
        lock.rollback()
        page.goto(base + "/kanban/")
        lock.execute("BEGIN IMMEDIATE")
        drag(page)
        expect(page.locator("#move-message")).to_contain_text("Database busy")
        expect(page.locator('.notice[data-level="success"]')).to_have_count(0)
        expect(page.locator("#todo-count")).to_have_text("1")
        lock.rollback()
        drag(page)
        expect(page.locator("#inprogress-count")).to_have_text("1")
        print("PASS inline rollback and Kanban retry after real lock")

        page.goto(base + "/admin/workflow/task/add/")
        page.fill("#id_title", "Admin test")
        expect(page.locator("#id_submission_key")).to_have_count(1)
        lock.execute("BEGIN IMMEDIATE")
        page.locator("[name=_save]").click()
        expect(page.locator("#task_form")).to_contain_text("Database busy")
        expect(page.locator("#id_title")).to_have_value("Admin test")
        lock.rollback()
        print("PASS admin retained inputs after a real lock")

        for role, path in (("reviewer", "/manager-dashboard/"), ("member", "/dashboard/")):
            mobile = browser.new_page(viewport={"width": 320, "height": 780})
            login(mobile, base, role, password)
            mobile.goto(base + path)
            for width in (320, 390):
                mobile.set_viewport_size({"width": width, "height": 780})
                check_width(mobile)
                assert mobile.locator(".metric strong").evaluate_all(
                    "nodes => nodes.length >= 3 && nodes.every(n => n.scrollWidth <= n.clientWidth)")
            mobile.get_by_role("button", name="Toggle navigation").click()
            expect(mobile.locator("#navbarContent")).to_be_visible()
            check_width(mobile)
            mobile.close()
        print("PASS 320 and 390px manager/member counts and mobile navigation")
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
        username="reviewer", password=password, employee_id="M", is_first_login=False, is_staff=True,
    )
    from django.contrib.auth.models import Permission
    user.groups.add(Group.objects.create(name="Manager"))
    user.user_permissions.add(Permission.objects.get(content_type__app_label="workflow", codename="add_task"))
    CustomUser.objects.create_user(
        username="member", password=password, employee_id="A", is_first_login=False,
    )
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application())) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            exercise(f"http://127.0.0.1:{server.server_port}", password)
        finally:
            server.shutdown()
            thread.join()
    task = Task.objects.get()
    assert task.status == "in_progress" and task.assigned_to_id and task.submission_id


if __name__ == "__main__":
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
