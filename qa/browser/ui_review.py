"""Run with phase_10.py --ui using the long title and disposable admin."""
from playwright.sync_api import expect

from in_place import in_place


def check_ui(browser, base, password):
    page = browser.new_page(viewport={"width": 320, "height": 710})
    page.set_default_timeout(8000)
    page.goto(base + "/login/?next=/tasks/create/")
    page.fill("#username", "admin")
    page.fill("#password", password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/tasks/create/")
    page.locator("main form button").click()
    expect(page.locator("#id_title_error")).to_be_visible()
    expect(page.locator("#id_title")).to_be_focused()
    page.locator(".menu-toggle").click()
    expect(page.locator("#navbarContent")).to_be_visible()
    page.keyboard.press("Escape")
    page.fill("#id_title", "Unsaved title")
    switch = page.locator(".workspace-picker a").first
    page.once("dialog", lambda dialog: dialog.dismiss())
    switch.click(no_wait_after=True)
    expect(page.locator("#id_title")).to_have_value("Unsaved title")
    page.once("dialog", lambda dialog: dialog.accept())
    switch.click()
    page.wait_for_url(base + "/demo/")
    page.goto(base + "/demo/tasks/create/")
    expect(page.locator("#id_title")).to_be_empty()
    print("PASS login return, invalid focus, mobile navigation and workspace draft protection")

    for action in ("change", "delete"):
        page.goto(base + f"/admin/workflow/task/1/{action}/")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(base + "/kanban/#lane-todo")
    move = page.locator("#todo [data-move=in_progress]")
    for dismiss in (False, True):
        page.route("**/status/htmx/", lambda route: route.fulfill(status=409, body=""), times=1)
        move.press("Enter")
        expect(move).to_be_disabled()
        expect(page.locator("#move-message a")).to_have_text("Reload board")
        if dismiss:
            page.locator("#move-message button").click()
        with page.expect_navigation():
            page.get_by_role("link", name="Reload", exact=False).click()
        expect(move).to_be_enabled()
        assert page.url.endswith("#lane-todo")

    with in_place(page):
        move.press("Enter")
    expect(page.locator("#last-move")).to_be_focused()
    page.locator('.lane-links a[href="#lane-in_progress"]').click()
    page.route("**/kanban/", lambda route: route.abort(), times=1)
    page.locator("#in_progress [data-move=todo]").click()
    expect(page.locator("#move-message")).to_contain_text("Status confirmed")
    with page.expect_navigation():
        page.locator("#move-message a").click()
    page.locator('.lane-links a[href="#lane-todo"]').click()
    expect(move).to_be_enabled()
    print("PASS admin width, anchored recovery, keyboard move and failed refresh after confirmed write")

    page.goto(base + "/tasks/1/")
    page.fill("#id_text", "New note")
    page.locator("form:has(textarea) button").click()
    page.wait_for_url(base + "/tasks/1/#comments")
    expect(page.locator("#comments")).to_be_in_viewport()
    fallback = browser.new_page(java_script_enabled=False)
    fallback.context.add_cookies(page.context.cookies())
    fallback.goto(base + "/kanban/")
    expect(fallback.locator(".card-moves")).to_be_hidden()
    fallback.goto(base + "/tasks/?sort=status")
    fallback.locator("tbody select").select_option("in_progress")
    fallback.get_by_role("button", name="Save status").click()
    fallback.wait_for_url(base + "/tasks/?sort=status")
    expect(fallback.locator("tbody select")).to_have_value("in_progress")
    fallback.close()
    page.close()
    print("PASS thread return and no-script status submission")
