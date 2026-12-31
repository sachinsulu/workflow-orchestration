"""Run on each revision with the same root interpreter and Chrome."""
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import phase_10 as harness
from product_audit import fixtures


def timing(get_response):
    from django.db import connection
    from django.template.backends.django import Template

    def measure(request):
        sql = []
        rendering = []
        render = Template.render

        def query(execute, statement, params, many, context):
            start = perf_counter()
            result = execute(statement, params, many, context)
            sql.append(perf_counter() - start)
            if request.path == "/manager-dashboard/" and "workflow_task" in statement:
                print("Analytics SQL ms", round(sql[-1] * 1000), flush=True)
            return result

        def template(*args, **kwargs):
            before = sum(sql)
            start = perf_counter()
            result = render(*args, **kwargs)
            rendering.append(perf_counter() - start - (sum(sql) - before))
            return result

        start = perf_counter()
        with connection.execute_wrapper(query), patch.object(Template, "render", template):
            response = get_response(request)
        response["X-Timings"] = json.dumps({
            "server": perf_counter() - start, "execute": sum(sql), "render": sum(rendering),
        })
        return response

    return measure


def benchmark(browser, base, cookie):
    page = browser.new_page(viewport={"width": 1366, "height": 768})
    page.context.add_cookies([dict(name="sessionid", value=cookie, url=base)])
    with ThreadPoolExecutor(1) as pool:
        pool.submit(fixtures, 100, 100).result()
        pool.submit(fixtures, 100000, 1000).result()
    rows = []
    for run in range(6):
        for path in ("/kanban/", "/kanban/?todo_page=4000", "/manager-dashboard/", "/tasks/"):
            start = perf_counter()
            response = page.goto(base + path)
            page.evaluate("document.fonts.ready")
            elapsed = perf_counter() - start
            assert response.status == 200 and page.url == base + path
            if run:
                times = json.loads(response.headers["x-timings"])
                times["browser"] = elapsed
                row = {key: round(value * 1000, 1) for key, value in times.items()}
                rows.append(dict(path=path, run=run, **row))
                print(rows[-1], flush=True)
    page.close()
    output = Path("qa/results/phase-11")
    output.mkdir(parents=True, exist_ok=True)
    (output / (sys.argv[1] + ".json")).write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] not in (["baseline"], ["candidate"]):
        raise SystemExit("Specify baseline or candidate")
    with tempfile.TemporaryDirectory() as tmp:
        settings = harness.settings
        settings.DATABASES["default"] = {"ENGINE": "django.db.backends.sqlite3", "NAME": Path(tmp) / "test.sqlite3"}
        settings.ALLOWED_HOSTS = ["127.0.0.1"]
        settings.MIDDLEWARE = ["__main__.timing", *settings.MIDDLEWARE]
        settings.DEBUG = False
        settings.LOGGING = {}
        harness.django.setup()
        from django.db import connections
        try:
            sys.argv.append("--benchmark")
            harness.benchmark = benchmark
            harness.run()
        finally:
            connections.close_all()
