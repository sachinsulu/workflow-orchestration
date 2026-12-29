"""Catch broken template moves and missing page assets in the test checkout."""
import re

from django.conf import settings
from django.contrib.staticfiles import finders
from django.template.loader import get_template


def project_templates():
    for folder in ("templates", "accounts/templates", "workflow/templates"):
        root = settings.BASE_DIR / folder
        for path in root.rglob("*.html"):
            yield path.relative_to(root).as_posix(), path


def test_feature_templates_and_shared_includes_resolve():
    for name, path in project_templates():
        assert get_template(name).origin.name == str(path)
        source = path.read_text(encoding="utf-8")
        for reference in re.findall(r"""{%\s*(?:extends|include)\s+['"]([^'"]+)""", source):
            get_template(reference)


def test_template_styles_and_scripts_are_discoverable():
    assets = set()
    for _, path in project_templates():
        source = path.read_text(encoding="utf-8")
        assets.update(re.findall(r"""{%\s*(?:static|asset)\s+['"]([^'"]+\.(?:js|css))['"]""", source))
    assert {"css/base/layout.css", "js/main.js"} <= assets
    for asset in assets:
        assert finders.find(asset), asset


def test_asset_changes_get_new_urls(tmp_path, monkeypatch):
    from workflow.templatetags.assets import asset

    css = tmp_path / "layout.css"
    monkeypatch.setattr(finders, "find", lambda name: str(css))
    css.write_text("body { color: black }")
    first = asset("css/base/layout.css")
    assert first.startswith("/static/css/base/layout.css?v=")
    assert asset("css/base/layout.css") == first
    css.write_text("body { color: white } /* new theme */")
    assert asset("css/base/layout.css") != first
