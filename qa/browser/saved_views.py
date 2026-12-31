"""Exercise private saved filters against the disposable product audit fixtures."""
import json
import statistics
import time
from pathlib import Path

from playwright.sync_api import expect


def exercise(page, base, cookie, browser):
    output = Path("qa/results/phase-11.3")
    output.mkdir(parents=True, exist_ok=True)
    page.set_default_timeout(8000)
    page.goto(base + "/tasks/?state=open&priority=High&page=2")
    popup = page.locator("#saved-views")
    trigger = page.get_by_role("button", name="Saved views", exact=True)
    trigger.press("Enter")
    expect(popup).to_be_visible()
    popup.locator("#view-name").fill("High & open")
    popup.get_by_role("button", name="Save view", exact=True).click()
    trigger.click()
    link = popup.get_by_role("link", name="High & open")
    expect(link).to_be_visible()
    assert "page=" not in link.get_attribute("href")
    popup.locator("summary").click()
    page.screenshot(path=output / "saved-list.png")
    popup.get_by_text("Set default", exact=True).click()
    second = browser.new_page(viewport={"width": 320, "height": 710}, has_touch=True, color_scheme="dark")
    second.context.add_cookies([dict(name="sessionid", value=cookie, url=base)])
    second.goto(base + "/kanban/")
    assert "state=open" in second.url and "priority=High" in second.url
    second.get_by_role("button", name="Saved views", exact=True).tap()
    menu = second.locator("#saved-views")
    expect(menu.get_by_text("Default", exact=True)).to_be_visible()
    menu.locator("summary").tap()
    assert menu.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
    second.screenshot(path=output / "saved-phone.png")
    menu.locator("input[aria-label^=Rename]").fill("My urgent work")
    menu.get_by_text("Rename", exact=True).tap()
    second.get_by_role("button", name="Saved views", exact=True).tap()
    menu.get_by_text("All tasks", exact=True).tap()
    second.wait_for_url("**/kanban/?all=1")
    second.close()
    page.goto(base + "/tasks/")
    trigger.click()
    popup.get_by_text("My urgent work", exact=True).click()
    expect(page.locator("[name=priority]")).to_have_value("High")
    page.goto(base + "/demo/tasks/")
    trigger.click()
    expect(popup).not_to_contain_text("My urgent work")
    page.keyboard.press("Escape")
    expect(popup).to_be_hidden()
    page.goto(base + "/tasks/")
    trigger.click()
    popup.locator("summary").click()
    page.once("dialog", lambda dialog: dialog.accept())
    popup.get_by_text("Delete view", exact=True).click()
    expect(page.locator(".notifications")).to_contain_text("View deleted")
    page.goto(base + "/kanban/")
    assert page.url == base + "/kanban/"
    print("PASS saved views across surfaces, contexts, desktop, phone, workspace and deletion", flush=True)


def measure(page, base):
    page.goto(base + "/tasks/?state=open&priority=High")
    page.locator("[popovertarget=saved-views]").first.click()
    page.fill("#view-name", "High priority")
    page.locator(".save-view button").click()
    page.locator("[popovertarget=saved-views]").first.click()
    page.locator("#saved-views summary").click()
    page.locator("#saved-views [value=default]").click()
    results = []
    for path in ("/tasks/", "/kanban/"):
        times = []
        for run in range(4):
            start = time.perf_counter()
            response = page.goto(base + path)
            page.evaluate("document.fonts.ready")
            elapsed = round((time.perf_counter() - start) * 1000)
            assert response.status == 200 and "priority=High" in page.url
            assert page.locator(".task-card, .queue-table tr[id]").count() == 25
            if run:
                times.append(elapsed)
        results.append(dict(path=path, ms=times, median=statistics.median(times), bytes=len(response.body())))
    print(results)
    path = Path("qa/results/phase-11.3")
    path.mkdir(parents=True, exist_ok=True)
    (path / "saved_views.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
