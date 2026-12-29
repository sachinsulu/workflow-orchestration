"""Read-only Chrome measurements on disposable SQLite fixtures, never the local database."""
import json
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path

import phase_10 as harness

RESULTS = Path("qa/results/product-audit")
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


def run_audit(browser, base, cookie):
    page = browser.new_page(viewport={"width": 1366, "height": 768})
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
                                  const r=e.getBoundingClientRect();return r.top>=0 && r.bottom<=innerHeight
                                }).length,progress:pos('#lane-in_progress'),done:pos('#lane-done')};
                        }""", selector)
                        record(path=path, size=[width, height], **metrics)
                        if width in (1366, 390):
                            page.screenshot(path=RESULTS / f"{path.strip('/')}-{width}.png")
                            if path == "/kanban/":
                                page.evaluate("window.scrollTo(0, 1800)")
                                page.screenshot(path=RESULTS / f"scrolled-{width}.png")
                                record(scroll=page.evaluate("scrollY"), width=width,
                                       remaining=page.evaluate("""()=>[...document.querySelectorAll('.lane')].map(l=>
                                       l.getBoundingClientRect().bottom).map(Math.round)"""))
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
