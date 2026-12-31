"""Chrome measurements and interaction checks on disposable SQLite fixtures, never the local database."""
import json
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

from playwright.sync_api import expect

import phase_10 as harness
from in_place import in_place

RESULTS = Path("qa/results/phase-10.5")
DIRECTORY = "--directory" in sys.argv


def fixtures(count, employees):
    from django.db import connections
    from django.utils import timezone
    from accounts.models import CustomUser, SignupRequest
    from workflow.models import Task

    try:
        start = SignupRequest.objects.count()
        for lower in range(start, employees, 1000):
            batch = range(lower, min(lower + 1000, employees))
            CustomUser.objects.bulk_create([
                CustomUser(username=f"worker{i}", name=f"Employee {i // 2}", employee_id=f"E{i}",
                           is_first_login=False, password="!") for i in batch
            ])
            SignupRequest.objects.bulk_create([
                SignupRequest(name=f"Applicant {i}", employee_id=f"A{i}") for i in batch
            ])
        today = timezone.localdate()
        start = Task.objects.filter(status="todo").count()
        for lower in range(start, count, 1000):
            Task.objects.bulk_create([
                Task(title=f"Review supplier invoice {i:06d}", assigned_to_id=2 + i % employees,
                     description="Check the purchase order and send any discrepancies to the finance team.",
                     priority=("High", "Medium", "Low")[i % 3], due_date=today + timedelta(days=i % 14 - 4))
                for i in range(lower, min(lower + 1000, count))
            ])
        if count == 100 and not Task.objects.filter(status="done").exists():
            for status, size in (("in_progress", 3), ("done", 2)):
                for i in range(size):
                    Task.objects.create(title=f"Confirm PO {i}", status=status, assigned_to_id=2)
    finally:
        connections.close_all()


def fill_lanes():
    from django.db import connections
    from workflow.models import Task

    try:
        fixtures(100, 100)
        for state in ("in_progress", "done"):
            for i in range(27):
                Task.objects.create(title=f"Additional {i}", status=state, assigned_to_id=2, priority="High")
    finally:
        connections.close_all()


def interactions(page, base):
    page.set_default_timeout(10000)
    page.goto(base + "/kanban/")
    assert page.locator(".task-card").count() == 75
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1")
    bucket = page.locator("#todo")
    bucket.evaluate("el => el.scrollTop = 1800")
    assert page.locator("#done").evaluate("el => el.scrollTop") == 0
    expect(page.locator("#lane-in_progress h2")).to_be_in_viewport()
    expect(page.locator("#lane-todo nav")).to_be_in_viewport()
    card = bucket.locator("article").nth(12)
    card.scroll_into_view_if_needed()
    offset = bucket.evaluate("el => el.scrollTop")
    card.locator("a").click()
    page.get_by_text("Back to board", exact=False).click()
    page.wait_for_function("offset => Math.abs(document.querySelector('#todo')?.scrollTop-offset)<2", arg=offset)
    moved = card.get_attribute("data-task-id")
    reads = []
    page.on("response", lambda response: reads.append(response)
            if response.request.method == "GET" and response.request.resource_type == "fetch" else None)
    started = time.perf_counter()
    with in_place(page):
        card.locator("button").press("Enter")
    print("Board move and refresh ms", round((time.perf_counter() - started) * 1000))
    assert len(reads) == 1
    assert reads[0].headers.get("x-task-user")
    assert b"<html" not in reads[0].body().lower()
    print("Board refresh bytes", len(reads.pop().body()))
    assert f"/tasks/{moved}/" in page.locator("#last-move").get_attribute("href")
    assert abs(bucket.evaluate("el => el.scrollTop") - offset) < 5
    page.goto(base + "/tasks/")
    search = page.locator("[name=q]")
    search.fill("Unsubmitted")
    started = time.perf_counter()
    with in_place(page):
        page.locator("tbody select").first.select_option("in_progress")
    print("Queue change and refresh ms", round((time.perf_counter() - started) * 1000))
    assert len(reads) == 1
    assert reads[0].headers.get("x-task-user")
    assert b"<html" not in reads[0].body().lower()
    print("Queue refresh bytes", len(reads.pop().body()))
    expect(search).to_have_value("Unsubmitted")
    page.goto(base + "/tasks/create/")
    page.locator(".people-search input").fill("E99")
    expect(page.locator("#id_assigned_to option")).to_have_count(2)
    page.select_option("#id_assigned_to", label="Employee 49 (@worker99)")
    page.fill("#id_title", "Bounded search")
    page.locator("main button[type=submit]").click()
    page.get_by_text("View created task", exact=True).click()
    expect(page.locator("main")).to_contain_text("Employee 49")
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(base + "/kanban/#lane-done")
    expect(page.locator("#lane-todo")).to_be_hidden()
    page.locator("#lane-done nav a").last.tap()
    page.wait_for_url("**/kanban/?done_page=2#lane-done")
    expect(page.locator("#done article").first).to_be_in_viewport()
    page.set_viewport_size({"width": 1366, "height": 768})
    page.goto(base + "/kanban/")
    start = page.locator("#todo article").first.bounding_box()
    end = page.locator("#in_progress").bounding_box()
    page.mouse.move(start["x"] + 6, start["y"] + 8)
    page.mouse.down()
    page.mouse.move(end["x"] + 30, end["y"] + end["height"] - 10, steps=18)
    page.wait_for_function("document.querySelector('#in_progress').scrollTop > 0", timeout=3000)
    page.mouse.move(end["x"] + 30, end["y"] + 10, steps=8)
    page.wait_for_function("document.querySelector('#in_progress').scrollTop === 0", timeout=3000)
    page.keyboard.press("Escape")
    page.mouse.up()
    page.route("**/kanban/", lambda route: route.fulfill(
        status=200, headers={"X-Task-User": "another-user"},
        body='<div id="board-content">Wrong session</div>',
    ), times=1)
    assert page.evaluate("""async () => {
        const current = document.querySelector('#board-content');
        try { await refreshTasks('#board-content'); }
        catch (error) { return error.message === 'Unexpected view' && current.isConnected; }
        return false;
    }""")
    print("PASS session isolation, edge scroll, independent scroll, focus, returns, drafts, employee lookup, mobile paging")


def run_audit(browser, base, cookie):
    page = browser.new_page(has_touch="--interactions" in sys.argv, viewport={"width": 1366, "height": 768})
    page.context.add_cookies([dict(name="sessionid", value=cookie, url=base)])
    results = []

    def record(**values):
        results.append(values)
        print(values, flush=True)
        (RESULTS / ("directory.json" if DIRECTORY else "data.json")).write_text(json.dumps(results, indent=2), encoding="utf-8")

    def visit(path, repeats=1):
        times = []
        for _ in range(repeats):
            start = time.perf_counter()
            response = page.goto(base + path, timeout=60000)
            assert response.status == 200 and page.url == base + path
            page.evaluate("document.fonts.ready")
            times.append(round((time.perf_counter() - start) * 1000))
        record(tasks=count, people=employees, path=path, ms=times, median=statistics.median(times),
               html=len(response.body()), cards=page.locator(".task-card").count(),
               options=page.locator("main select option").count())

    with ThreadPoolExecutor(1) as pool:
        if "--views" in sys.argv:
            import saved_views
            pool.submit(fixtures, 100, 100).result()
            saved_views.exercise(page, base, cookie, browser)
            if "--scale" in sys.argv:
                pool.submit(fixtures, 100000, 1000).result()
                saved_views.measure(page, base)
            page.close()
            return
        if "--interactions" in sys.argv:
            pool.submit(fill_lanes).result()
            interactions(page, base)
            page.close()
            return
        if DIRECTORY:
            count = employees = 100000
            pool.submit(fixtures, count, employees).result()
            for path in ("/users/?page=4000", "/pending-requests/?page=4000", "/users/?q=E99999",
                         "/tasks/create/", "/tasks/"):
                visit(path)
            page.close()
            return
        for count, employees in [(0, 0), (1, 1), (10, 10), (100, 100), (1000, 1000), (100000, 1000)]:
            pool.submit(fixtures, count, employees).result()
            for route in ("/kanban/", "/tasks/", "/tasks/create/", "/users/", "/pending-requests/"):
                visit(route, 3 if count == 100000 else 1)
            if count == 100:
                for path, selector in [("/kanban/", "#todo .task-card"), ("/tasks/", "tbody tr[id]"),
                                       ("/users/", "tbody tr"), ("/pending-requests/", "tbody tr")]:
                    page.goto(base + path)
                    page.evaluate("document.fonts.ready")
                    for width, height in [(1920, 1080), (1366, 768), (1024, 768), (800, 900),
                                          (768, 1024), (390, 844), (320, 710)]:
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate("scrollTo(0,0)")
                        metrics = page.evaluate("""sel => {
                            const pos = s => Math.round(document.querySelector(s)?.getBoundingClientRect().top ?? -1);
                            return {height:document.documentElement.scrollHeight,
                                excess:document.documentElement.scrollWidth-innerWidth,
                                visible:[...document.querySelectorAll(sel)].filter(e=>{
                                  const r=e.getBoundingClientRect();
                                  const lane=e.closest('.bucket')?.getBoundingClientRect();
                                  return r.height>0 && r.top>=Math.max(0,lane?.top || 0)
                                    && r.bottom<=Math.min(innerHeight,lane?.bottom || innerHeight)
                                }).length,progress:pos('#lane-in_progress'),done:pos('#lane-done')};
                        }""", selector)
                        record(path=path, size=[width, height], **metrics)
                        if width in (1366, 390):
                            page.screenshot(path=RESULTS / f"{path.strip('/')}-{width}.png")
                            if path == "/kanban/":
                                page.evaluate("innerWidth > 800 ? document.querySelector('#todo').scrollTop = 1800 : window.scrollTo(0,1800)")
                                page.screenshot(path=RESULTS / f"scrolled-{width}.png")
                                record(scroll=page.evaluate("scrollY"), width=width,
                                       lane_scroll=page.locator("#todo").evaluate("el => el.scrollTop"),
                                       remaining=page.evaluate("""()=>[...document.querySelectorAll('.lane')].map(l=>
                                       l.getBoundingClientRect().bottom).map(Math.round)"""))
                                page.locator("#todo").evaluate("el => el.scrollTop = 0")
                page.set_viewport_size(dict(width=1366, height=768))
            if count == 100000:
                for path in ("/kanban/?todo_page=4000", "/tasks/?page=4000", "/tasks/?q=099999",
                             "/", "/dashboard/", "/manager-dashboard/"):
                    visit(path, 3)
                page.goto(base + "/tasks/create/")
                record(choices=page.locator("#id_assigned_to option").all_text_contents()[:6])
    page.close()


if __name__ == "__main__":
    RESULTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        settings = harness.settings
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3"}
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.DEBUG = False
        settings.LOGGING = {}
        harness.django.setup()
        from django.db import connections
        try:
            sys.argv.append("--benchmark")
            harness.benchmark = run_audit
            harness.run()
        finally:
            connections.close_all()
