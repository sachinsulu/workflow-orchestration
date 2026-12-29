"""Exercise both Queue appearances via phase_10.py --themes."""
from pathlib import Path

from playwright.sync_api import expect


def check_appearances(browser, base, password):
    folder = Path("qa/results/phase-10.2")
    errors = []
    context = browser.new_context(color_scheme="dark", reduced_motion="reduce")
    page = context.new_page()
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.set_default_timeout(8000)
    root = page.locator("html")
    picker = page.locator("#appearance")

    def capture(path, theme, width):
        page.set_viewport_size({"width": width, "height": 850})
        response = page.goto(base + "/" + path)
        assert response.status == 200 and page.url == base + "/" + path, page.url
        expect(root).to_have_attribute("data-bs-theme", theme)
        page.evaluate("document.fonts.ready")
        bg = "rgb(23, 26, 32)" if theme == "dark" else "rgb(255, 255, 255)"
        expect(page.locator("body")).to_have_css("background-color", bg)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path, theme, width)
        if path == "tasks/create/":
            ink = "rgb(242, 245, 252)" if theme == "dark" else "rgb(22, 27, 36)"
            expect(page.locator('link[href*="/css/base/layout.css?v="]')).to_have_count(1)
            for selector in (".editor", "#id_title", "#id_description", "#id_due_date", "#id_assigned_to"):
                expect(page.locator(selector)).to_have_css("background-color", bg)
                expect(page.locator(selector)).to_have_css("color", ink)
        name = path.strip("/").replace("/", "-") or "home"
        page.screenshot(path=folder / f"{name}-{theme}-{width}.png")

    capture("login/", "dark", 390)
    page.emulate_media(color_scheme="light")
    expect(root).to_have_attribute("data-bs-theme", "light")
    capture("login/", "light", 320)
    capture("signup/", "light", 1366)
    picker.select_option("dark")
    capture("signup/", "dark", 320)
    capture("login/", "dark", 1366)
    page.fill("#username", "admin")
    page.fill("#password", password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")
    expect(picker).to_have_value("dark")
    for theme in ("dark", "light"):
        page.set_viewport_size({"width": 1366, "height": 850})
        picker.select_option(theme)
        for width in (1366, 320):
            for path in ("", "dashboard/", "manager-dashboard/", "tasks/", "tasks/1/", "tasks/1/edit/",
                         "tasks/create/", "tasks/1/update/", "kanban/", "users/", "pending-requests/",
                         "create-user/1/", "workspaces/", "profile/", "change-password/"):
                capture(path, theme, width)
                if path == "tasks/1/":
                    page.locator('a[href="#comments"]').press("Enter")
                    expect(page.locator("#comments")).to_be_focused()
                if path == "users/":
                    page.locator(".directory summary").first.press("Enter")
                    expect(page.get_by_text("dara@example.org")).to_be_visible()
                if path == "dashboard/":
                    page.locator(".metric").nth(1).press("Enter")
                    page.wait_for_url(base + "/kanban/#lane-in_progress")
        print("PASS", theme, "desktop and phone, contacts and board links")
    page.locator(".menu-toggle").press("Enter")
    picker.select_option("system")
    page.emulate_media(color_scheme="dark")
    expect(root).to_have_attribute("data-bs-theme", "dark")
    context.clear_cookies()
    page.goto(base + "/login/")
    page.fill("#username", "member")
    page.fill("#password", password)
    page.keyboard.press("Enter")
    page.wait_for_url(base + "/")
    for theme in ("dark", "light"):
        page.emulate_media(color_scheme=theme)
        capture("profile/edit/", theme, 320)
    assert not errors, errors
    context.close()
    print("PASS system changes and manual appearance across sign-in")
