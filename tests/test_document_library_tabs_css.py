"""Floating Library tab strip must stay above the Documents panel.

In floating mode the Library is a height-constrained flex column. The tab strip
used to keep the browser-default flex-shrink, so the Documents panel could
collapse/cover it. These are source-level CSS assertions because the modal is
browser-coupled.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STYLE = (ROOT / "static/style.css").read_text(encoding="utf-8")


def test_floating_library_header_and_tabs_dont_shrink():
    assert (
        "#doclib-modal .modal-header,\n"
        "#doclib-modal .lib-tabs {\n"
        "  flex: 0 0 auto;\n"
        "}"
    ) in STYLE


def test_floating_library_tabs_paint_above_the_panel():
    assert (
        "#doclib-modal .lib-tabs {\n"
        "  position: relative;\n"
        "  z-index: 3;\n"
        "  background: var(--bg);\n"
        "}"
    ) in STYLE


def test_fullscreen_and_docked_flex_rules_are_still_present():
    assert "#doclib-modal.doclib-fullscreen .lib-tabs," in STYLE
    assert "#doclib-modal.modal-right-docked .lib-tabs," in STYLE
    assert "#doclib-modal.modal-left-docked .lib-tabs {" in STYLE
