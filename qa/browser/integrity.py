"""Run with phase_10.py --integrity against a disposable database."""
from pathlib import Path

from django.utils import timezone
from in_place import in_place
from playwright.sync_api import expect


def check_integrity(browser, base, password):
    output = Path("qa/results/phase-10.3")
    errors = []

    def login(role, width):
        page = browser.new_page(viewport={"width": width, "height": 850})
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(8000)
        page.goto(base + "/login/")
        page.fill("#username", role)
        page.fill("#password", password)
        page.keyboard.press("Enter")
        page.wait_for_url(base + "/")
        return page

    manager = login("manager", 1366)
    member = login("member", 390)
    manager.goto(base + "/tasks/create/")
    expect(manager.locator("select[name=status]")).to_have_count(0)
    manager.screenshot(path=output / "create.png")
    manager.goto(base + "/tasks/1/edit/")
    expect(manager.locator("#id_due_date")).to_have_accessible_description(
        "Keep the overdue date or choose today or later.")
    manager.fill("#id_due_date", timezone.localdate().isoformat())
    manager.get_by_role("button", name="Save Changes").click()
    manager.wait_for_url(base + "/tasks/")
    member.goto(base + "/tasks/")
    status = member.locator("#task-row-1 select")
    expect(status.locator('option[value="done"]')).to_have_count(0)
    for value in ("in_progress", "done"):
        with in_place(member):
            status.select_option(value)
        expect(status).to_have_value(value)
    expect(status).to_be_disabled()
    expect(member.locator("#task-row-1 .queue-title")).to_be_focused()
    member.locator("#task-row-1 .queue-title").press("Enter")
    expect(member.get_by_text("Update status", exact=True)).to_have_count(0)
    member.locator("#history a").click()
    expect(member.locator("#history")).to_contain_text("Owner at completion")
    assert member.evaluate("document.documentElement.scrollWidth <= innerWidth")
    member.screenshot(path=output / "history.png", full_page=True)
    member.fill("#id_text", "Invoice totals confirmed.")
    member.get_by_role("button", name="Post Comment").click()
    expect(member.get_by_text("Invoice totals confirmed.", exact=True)).to_have_count(1)
    manager.goto(base + "/manager-dashboard/")
    expect(manager.locator("main")).to_contain_text("0 of 1 on time")
    expect(manager.locator("main")).to_contain_text("1 of 1 on time")
    manager.screenshot(path=output / "deadlines.png")
    manager.goto(base + "/tasks/1/update/")
    manager.select_option("#status", "todo")
    manager.get_by_role("button", name="Update status").click()
    manager.wait_for_url(base + "/tasks/")
    manager.goto(base + "/tasks/1/")
    manager.locator("#history a").click()
    expect(manager.locator("#history")).to_contain_text("Reopened")
    manager.goto(base + "/tasks/2/")
    manager.get_by_role("button", name="Retry automatic assignment").click()
    expect(manager.locator(".notice")).to_contain_text("Assigned to manager")
    manager.reload()
    expect(manager.get_by_role("button", name="Retry automatic assignment")).to_have_count(0)
    assert not errors, errors
    print("PASS manager and member handoff, locked completion, history, reporting, comments and assignment")
