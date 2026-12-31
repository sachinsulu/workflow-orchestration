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

    def check_descriptions():
        missing = page.locator("main [aria-describedby]").evaluate_all(r"""fields =>
            fields.flatMap(field => field.getAttribute('aria-describedby').split(/\s+/)
                .filter(id => !document.getElementById(id)?.innerText.trim()
                    || !document.getElementById(id).getClientRects().length))""")
        assert not missing, (page.url, missing)

    def capture(path, theme, width):
        page.set_viewport_size({"width": width, "height": 850})
        response = page.goto(base + "/" + path)
        assert response.status == 200 and page.url == base + "/" + path, page.url
        expect(root).to_have_attribute("data-bs-theme", theme)
        page.evaluate("document.fonts.ready")
        bg = "rgb(23, 26, 32)" if theme == "dark" else "rgb(255, 255, 255)"
        expect(page.locator("body")).to_have_css("background-color", bg)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (path, theme, width)
        if page.locator(".editor-page").count():
            check_descriptions()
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
                    page.wait_for_url(base + "/kanban/?all=1#lane-in_progress")
        for path in ("tasks/create/", "profile/", "change-password/"):
            page.goto(base + "/" + path)
            page.evaluate("document.fonts.ready")
            for width in (1920, 1366, 1051, 1050, 768, 390, 320):
                page.set_viewport_size({"width": width, "height": 710})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                card = page.locator(".editor").bounding_box()
                rail = page.locator(".rail").bounding_box()["width"] if width > 1050 else 0
                assert abs(2 * card["x"] + card["width"] - width - rail) < 2, (path, width, card)
                if path == "tasks/create/":
                    bar = page.locator(".workspace-bar").bounding_box()
                    assert abs(bar["x"] - card["x"]) < 1 and abs(bar["width"] - card["width"]) < 1
                    expect(page.locator("#id_title")).to_have_accessible_name("Title Required")
                    expect(page.locator("#id_assigned_to")).to_have_accessible_description(
                        "Automatic assignment picks an eligible person with the fewest open tasks.")
                name = path.strip("/").replace("/", "-")
                page.screenshot(path=Path("qa/results/phase-10.4") / f"{name}-{theme}-{width}.png",
                                full_page=True)
        page.get_by_label("Current password").focus()
        for selector in ("#id_new_password1", "#id_new_password2", "main button[type=submit]", "main a.btn"):
            page.keyboard.press("Tab")
            expect(page.locator(selector)).to_be_focused()
            expect(page.locator(selector)).to_be_in_viewport()
        page.get_by_label("Current password").fill("wrong")
        page.get_by_label("New password", exact=True).fill("Example-password-983")
        page.get_by_label("Confirm new password").fill("Different-password-238")
        page.locator("main button[type=submit]").press("Enter")
        expect(page.locator("#id_old_password_error")).to_be_visible()
        expect(page.locator("#id_new_password2_error")).to_be_visible()
        check_descriptions()
        print("PASS", theme, "editor alignment, field help, password errors, contacts and board links")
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
