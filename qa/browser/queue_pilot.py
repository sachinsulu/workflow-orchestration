"""Run through phase_10.py --queue on its disposable database."""
from ast import literal_eval
from datetime import date, timedelta
from pathlib import Path

from in_place import in_place
from playwright.sync_api import expect


def seed_queue():
    from accounts.models import CustomUser
    from workflow.models import Task

    prototype = Path("docs/phase-10.2/concepts.html").read_text(encoding="utf-8")

    def fixture(name):
        return literal_eval(prototype.split(f"const {name} = ", 1)[1].split("]", 1)[0] + "]")

    people = [CustomUser.objects.create(username=f"owner{i}", name=name, employee_id=f"O{i}", is_first_login=False)
              for i, name in enumerate(fixture("people"))]
    sample = literal_eval(prototype.split("const sample = ", 1)[1].split("let mode", 1)[0])
    for title, owner, status, day, priority in sample:
        Task.objects.create(title=title, assigned_to=people[owner], status=Task.STATUS_CHOICES[status][0],
                            priority=fixture("priorities")[priority],
                            due_date=date(2026, 12, 22) + timedelta(days=day) if day < 5 else None)


def check_queue(browser, base, password):
    page = browser.new_context().new_page()
    page.set_default_timeout(8000)
    page.goto(base + "/login/")
    page.fill("#username", "manager")
    page.fill("#password", password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")
    page.goto(base + "/tasks/")
    rows = page.locator("tbody tr[id]")
    expect(rows).to_have_count(14)
    for width in (1366, 1051, 768, 390, 320):
        page.set_viewport_size({"width": width, "height": 850})
        page.evaluate("document.fonts.ready")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        count = rows.evaluate_all("rs => rs.filter(r => r.getBoundingClientRect().bottom <= innerHeight).length")
        print(width, count, "complete tasks")
        page.screenshot(path=f"qa/results/phase-10.2/queue-live-{width}.png")
        page.evaluate("document.documentElement.style.fontSize = '200%'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        page.evaluate("document.documentElement.style.fontSize = ''")

    menu = rows.first.locator("summary")
    menu.press("Enter")
    page.keyboard.press("Tab")
    expect(rows.first.get_by_text("Edit", exact=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(menu).to_be_focused()
    page.locator(".task-filters summary").click()
    owner = page.get_by_label("Assigned to", exact=True)
    value = owner.locator("option", has_text="Mina Rai").get_attribute("value")
    with in_place(page):
        owner.select_option(value)
    expect(rows).to_have_count(4)
    filtered = page.url
    with in_place(page):
        page.go_back()
    expect(rows).to_have_count(14)
    with in_place(page):
        page.go_forward()
    expect(rows).to_have_count(4)
    assert page.url == filtered
    print("PASS in-place owner filter and Back/Forward navigation")
    stale = page.context.new_page()
    stale.goto(page.url)
    row = "#" + rows.filter(has=page.locator('option[value="in_progress"][selected]')).first.get_attribute("id")
    status = page.locator(row + " select")
    pending = []
    page.route("**/update/", lambda route: pending.append(route))
    status.select_option("done")
    expect(status).to_be_disabled()
    expect(page.locator("#row-feedback")).to_contain_text("Saving")
    with in_place(page):
        pending.pop().continue_()
    expect(status).to_have_value("done")
    expect(status).to_be_focused()
    with in_place(stale):
        stale.locator(row + " select").select_option("todo")
    expect(stale.locator(".notice")).to_contain_text("Task changed")
    expect(stale.locator(row + " select")).to_have_value("done")
    page.unroute("**/update/")
    page.route("**/update/", lambda route: route.abort())
    status.select_option("todo")
    expect(page.locator("#row-feedback")).to_contain_text("Save unconfirmed")
    page.get_by_text("Reload task list").click()
    expect(status).to_have_value("done")
    page.unroute("**/update/")
    with in_place(page):
        status.select_option("todo")
    expect(status).to_have_value("todo")
    print("PASS actions, owner filtering, slow save, focus, stale revision, network failure and retry")
