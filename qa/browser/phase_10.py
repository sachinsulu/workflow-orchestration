"""Check role layouts offline, or time the board with --benchmark."""
import os
import secrets
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Thread
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

import django
from django.conf import settings
from in_place import in_place
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"


class BrowserServer(WSGIServer):
    # Chrome opens parallel connections for each uncached local asset.
    request_queue_size = 128


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def benchmark(browser, base, cookie):
    from django.db import connections
    from workflow.models import Task

    def seed(start, stop):
        try:
            Task.objects.bulk_create([
                Task(title=f"Review project proposal {i}",
                     description="Share feedback with the product team.",
                     status=["todo", "in_progress"][i % 2],
                     priority=["Low", "Medium", "High"][i % 3], assigned_to_id=1)
                for i in range(start, stop)
            ])
        finally:
            connections.close_all()

    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.context.add_cookies([dict(name="sessionid", value=cookie, url=base)])
    with ThreadPoolExecutor(1) as executor:
        for start, stop in [(0, 100), (100, 1000)]:
            executor.submit(seed, start, stop).result()
            times = []
            for _ in range(6):
                t = time.perf_counter()
                response = page.goto(base + "/kanban/")
                assert response.status == 200
                page.evaluate("() => new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))")
                times.append(round(1000 * (time.perf_counter() - t)))
            print(stop, len(response.body()), page.locator("[data-task-id]").count(),
                  times, statistics.median(times[1:]))


def exercise(browser, base, password):
    for role in ("member", "manager", "admin"):
        page = browser.new_page()
        errors = []

        def local_only(route):
            if route.request.url.startswith(base + "/"):
                route.continue_()
            else:
                errors.append(route.request.url)
                route.abort()

        page.route("**/*", local_only)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        page.set_default_timeout(15000)
        page.goto(base + "/login/")
        page.fill("#username", role)
        page.fill("#password", password)
        page.keyboard.press("Enter")
        page.wait_for_url(base + "/")
        paths = ["", "dashboard/", "kanban/", "tasks/", "tasks/1/", "tasks/1/update/",
                 "profile/", "change-password/"]
        if role != "member":
            paths += ["tasks/create/", "tasks/1/edit/", "manager-dashboard/", "users/"]
        if role == "admin":
            paths += ["pending-requests/", "create-user/1/"]
        else:
            paths.append("profile/edit/")
        for width in (1440, 320, 390):
            page.set_viewport_size({"width": width, "height": 850})
            for path in paths:
                response = page.goto(base + "/" + path)
                assert response.status == 200 and page.url == base + "/" + path, page.url
                page.evaluate("document.fonts.ready")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (role, width, path)
                assert page.evaluate("""Array.from(document.querySelectorAll('.table-responsive'))
                    .every(el => el.scrollWidth <= el.clientWidth + 1 || innerWidth > 760)"""), (role, width, path)
            page.goto(base + "/tasks/?q=unmatched")
            expect(page.get_by_text("No matching tasks.", exact=False)).to_be_visible()
            if width < 1050:
                page.locator(".menu-toggle").press("Enter")
                expect(page.locator("#navbarContent")).to_be_visible()
                page.keyboard.press("Escape")
                expect(page.locator(".menu-toggle")).to_be_focused()
                page.locator(".menu-toggle").click()
            page.locator('#navbarContent a[href="/kanban/"]').click()
            expect(page.locator("#todo-count")).to_have_text("1")
        if role == "member":
            page.goto(base + "/tasks/1/")
            page.fill("#id_text", "Offline review")
            page.locator("form:has(textarea) button").click()
            expect(page.get_by_text("Offline review")).to_be_visible()
        assert not errors, errors
        page.close()
        print("PASS", role, "desktop, 320 and 390 px with external requests blocked")


def check_workspaces(browser, base, password):
    context = browser.new_context(reduced_motion="reduce")
    page = context.new_page()
    page.goto(base + "/login/")
    page.fill("#username", "admin")
    page.fill("#password", password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")
    picker = page.get_by_role("navigation", name="Workspace", exact=True)
    for width in (1440, 320, 390):
        page.set_viewport_size({"width": width, "height": 900})
        page.goto(base + "/users/")
        expect(page.get_by_text("No employees in Real")).to_be_visible()
        for scope in ("real", "demo", "all"):
            if scope != "real":
                picker.get_by_role("link", name=("Compare" if scope == "all" else scope.title()), exact=True).press("Enter")
            if scope == "demo":
                page.wait_for_url(base + "/demo/users/")
                expect(page.get_by_role("heading", name="People (8)")).to_be_visible()
            if scope == "all":
                page.wait_for_url(base + "/workspaces/")
                expect(page.locator("tr").filter(has_text="Tasks").locator("td")).to_have_text(["0", "420", "420"])
                expect(page.locator("main form")).to_have_count(0)
            expect(picker.locator("[aria-current]")).to_have_text(("Compare" if scope == "all" else scope.title()))
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert picker.evaluate("el => [...el.children].every(c => c.offsetHeight >= 44 && c.offsetWidth >= 44)")
            if "--screenshots" in sys.argv:
                folder = Path(__file__).resolve().parents[1] / "results"
                folder.mkdir(exist_ok=True)
                page.screenshot(path=folder / f"workspace-{scope}-{width}.png")
        page.add_style_tag(content="html { font-size: 200% }")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        picker.get_by_role("link", name="Real", exact=True).click()
        page.wait_for_url(base + "/")
    page.goto(base + "/demo/tasks/create/")
    page.fill("#id_title", "Demo workspace check")
    other = page.context.new_page()
    other.goto(base + "/tasks/")
    page.locator("form[data-task-save] button").click()
    page.wait_for_url(base + "/demo/tasks/")
    page.goto(base + "/demo/tasks/?q=Demo+workspace+check")
    expect(page.locator("tbody tr")).to_have_count(1)
    for state in ("in_progress", "done", "todo", "in_progress", "done"):
        with in_place(page):
            page.locator("tbody select").select_option(state)
        expect(page.locator("tbody select")).to_have_value(state)
    expect(page.locator("tbody select")).to_have_value("done")
    other.reload()
    expect(other.locator("tbody")).to_contain_text("No tasks found")
    context.close()
    print("PASS workspace switching, keyboard, role counts, independent tabs and demo HTMX")


def run():
    from django.contrib.auth.models import Group
    from django.contrib.staticfiles.handlers import StaticFilesHandler
    from django.core.management import call_command
    from django.core.wsgi import get_wsgi_application
    from django.test import Client
    from accounts.models import CustomUser, SignupRequest
    from workflow.models import Task

    call_command("migrate", verbosity=0)
    password = secrets.token_urlsafe(24)
    admin = CustomUser.objects.create_user(username="admin", password=password, name="Test Manager",
                                           is_first_login=False, is_superuser=True, is_staff="--ui" in sys.argv, employee_id="R")
    timing = "--benchmark" in sys.argv
    if "--workspaces" in sys.argv and not timing:
        call_command("seed_demo_history", count=420)
    elif timing:
        client = Client()
        client.force_login(admin)
    else:
        manager = CustomUser.objects.create_user(username="manager", password=password,
                                                  employee_id="M", is_first_login=False)
        manager.groups.add(Group.objects.create(name="Manager"))
        member = CustomUser.objects.create_user(username="member", password=password, name="L" * 95,
                                                 employee_id="X", is_first_login=False)
        if "--integrity" in sys.argv:
            from datetime import timedelta
            from django.utils import timezone

            member.name = "Alex"
            member.save()
            Task.objects.create(title="Confirm invoices", assigned_to=member,
                                due_date=timezone.localdate() - timedelta(days=2))
            Task.objects.create(title="Pending assignment")
        elif "--themes" in sys.argv or "--queue" in sys.argv:
            from queue_pilot import seed_queue
            seed_queue()
            if "--themes" in sys.argv:
                member.name = "Dara Singh"
                member.email = "dara@example.org"
                member.department = "Support"
                member.save()
        else:
            Task.objects.create(title="T" * 100, description="D" * 400, assigned_to=member)
        SignupRequest.objects.create(name="N" * 95, employee_id="NEW")
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application()), server_class=BrowserServer,
                     handler_class=QuietHandler) as server:
        base = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as play:
                browser = play.chromium.launch(channel="chrome", headless=True)
                if timing:
                    benchmark(browser, base, client.cookies["sessionid"].value)
                elif "--workspaces" in sys.argv:
                    check_workspaces(browser, base, password)
                elif "--ui" in sys.argv:
                    from ui_review import check_ui
                    check_ui(browser, base, password)
                elif "--integrity" in sys.argv:
                    from integrity import check_integrity
                    check_integrity(browser, base, password)
                elif "--themes" in sys.argv:
                    from appearances import check_appearances
                    check_appearances(browser, base, password)
                elif "--queue" in sys.argv:
                    from queue_pilot import check_queue
                    check_queue(browser, base, password)
                else:
                    exercise(browser, base, password)
                browser.close()
        finally:
            server.shutdown()
            thread.join()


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
