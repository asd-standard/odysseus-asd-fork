"""Static checks for the `pzs-outline` chat fence and Download button."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MARKDOWN_JS = (ROOT / "static/js/markdown.js").read_text(encoding="utf-8")
CHAT_JS = (ROOT / "static/js/chat.js").read_text(encoding="utf-8")
STYLE_CSS = (ROOT / "static/style.css").read_text(encoding="utf-8")


def test_markdown_renders_pzs_outline_download_button():
    assert "pzs-outline" in MARKDOWN_JS
    assert "pzs-download" in MARKDOWN_JS
    assert "pzsBtn" in MARKDOWN_JS
    # The fence regex must accept the hyphenated language name.
    assert "([\\w-]+)?" in MARKDOWN_JS


def test_chat_posts_pzs_outline_to_builder():
    assert "/api/pzs/build" in CHAT_JS
    assert ".pzs-download" in CHAT_JS
    assert "JSON.parse(raw)" in CHAT_JS


def test_css_styles_pzs_download_button():
    assert "pre .pzs-download" in STYLE_CSS
    assert "pzs-outline-pre" in STYLE_CSS
