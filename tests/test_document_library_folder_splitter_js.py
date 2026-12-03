"""Resizable Library folder sidebar.

Source-structure assertions for the draggable divider between the folder tree
and the document grid. documentLibrary.js is browser-coupled and not
importable in pytest.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = (ROOT / "static/js/documentLibrary.js").read_text(encoding="utf-8")
STYLE = (ROOT / "static/style.css").read_text(encoding="utf-8")


def test_folder_sidebar_has_a_resize_handle_between_tree_and_grid():
    assert 'id="doclib-folder-sidebar"' in LIB
    assert 'id="doclib-folder-resize-handle"' in LIB
    assert 'class="doclib-folder-resize-handle"' in LIB
    assert 'role="separator"' in LIB
    # The divider is now the handle, not a fixed border on the sidebar.
    sidebar_start = LIB.index('id="doclib-folder-sidebar"')
    sidebar_tag = LIB[sidebar_start:LIB.index('>', sidebar_start)]
    assert "border-right" not in sidebar_tag


def test_folder_sidebar_width_is_persisted_and_clamped():
    assert "DOCLIB_FOLDER_WIDTH_KEY = 'doclib-folder-width'" in LIB
    assert "DOCLIB_FOLDER_MIN_WIDTH = 160" in LIB
    assert "DOCLIB_FOLDER_DEFAULT_WIDTH = 200" in LIB
    assert "DOCLIB_FOLDER_MAX_WIDTH = 600" in LIB
    assert "DOCLIB_FOLDER_CONTENT_MIN = 300" in LIB
    assert "DOCLIB_FOLDER_MOBILE_BREAKPOINT = 768" in LIB
    assert "function _readFolderWidth()" in LIB
    assert "function _saveFolderWidth(width)" in LIB
    assert "function _clampFolderWidth(value, row)" in LIB


def test_folder_sidebar_drag_is_wired_and_cleaned_up():
    assert "function _wireFolderResize(modal)" in LIB
    assert "handle.addEventListener('pointerdown', onPointerDown)" in LIB
    assert "window.addEventListener('pointermove', onPointerMove)" in LIB
    assert "window.addEventListener('pointerup', stopDragging)" in LIB
    assert "new ResizeObserver(() => sync())" in LIB
    assert "_doclibFolderResizeCleanup = _wireFolderResize(modal)" in LIB
    assert "if (_doclibFolderResizeCleanup)" in LIB
    assert "observer.disconnect()" in LIB


def test_folder_sidebar_divider_styles_and_mobile_hide():
    assert ".doclib-folder-resize-handle" in STYLE
    assert "cursor: col-resize" in STYLE
    assert "touch-action: none" in STYLE
    assert "body.doclib-folder-resizing" in STYLE
    assert "@media (max-width: 767px)" in STYLE
    assert ".doclib-folder-resize-handle { display: none; }" in STYLE
