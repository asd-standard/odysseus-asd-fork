"""Single-document Library Export must preserve an existing extension.

The Library's per-document Export appended a language-derived extension, so a
ZooUI ``board.pzs`` document downloaded as ``board.pzs.txt``. It now follows the
same rule as the multi-select and zip exports: if the title already contains a
dot, keep the title as-is.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIB_JS = (ROOT / "static/js/documentLibrary.js").read_text(encoding="utf-8")


def test_single_export_preserves_existing_extension():
    start = LIB_JS.index("label: 'Export'")
    end = LIB_JS.index("label: _libraryArchivedView", start)
    body = LIB_JS[start:end]
    assert "(full.title && full.title.includes('.') ? '' : ext)" in body
    assert "a.download = (full.title || 'document') + ext;" not in body


def test_multi_export_keeps_its_existing_extension_rule():
    # The bulk exporter already had the right rule; guard against a regression.
    assert "(doc.title && doc.title.includes('.') ? '' : ext)" in LIB_JS
