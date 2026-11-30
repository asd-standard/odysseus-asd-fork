"""Source-level guards for the PzsWebVisualizer integration.

The viewer is a prebuilt static bundle and the frontend wiring is browser
coupled, so these pin the shape of the integration: the viewer mount, the
source endpoint, the shared helper, and the Library/editor entry points.
"""

from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]


def test_viewer_bundle_and_mount_exist():
    assert (_REPO / "static" / "pzs-viewer" / "index.html").is_file()
    app_src = (_REPO / "app.py").read_text(encoding="utf-8")
    assert '"/pzs-viewer"' in app_src
    assert 'name="pzs-viewer"' in app_src


def test_source_endpoint_uses_the_pure_builder():
    src = (_REPO / "routes" / "document" / "document_routes.py").read_text(encoding="utf-8")
    assert '"/api/document/{doc_id}/pzs"' in src
    assert "build_markdown_outline" in src
    assert "asyncio.to_thread" in src
    assert "import subprocess" not in src
    assert "subprocess." not in src


def test_shared_helper_builds_the_viewer_url():
    helper = (_REPO / "static" / "js" / "pzsViewer.js").read_text(encoding="utf-8")
    assert "/pzs-viewer/" in helper
    assert "pzsUrl" in helper
    assert "saveUrl" in helper
    assert "/api/document/" in helper
    assert "isSceneDocument" in helper


def test_library_has_open_and_edit_paths():
    lib = (_REPO / "static" / "js" / "documentLibrary.js").read_text(encoding="utf-8")
    assert "openPzsViewer" in lib
    assert "libraryEditDocument" in lib
    assert "libraryEditAny" in lib
    assert "Preview scene" in lib


def test_editor_has_scene_preview_button():
    editor = (_REPO / "static" / "js" / "document.js").read_text(encoding="utf-8")
    assert "doc-scene-preview-btn" in editor
    assert "isSceneDocument" in editor
    assert "openPzsViewer" in editor


def test_viewer_bundle_notifies_open_library_after_save():
    assets = sorted((_REPO / "static" / "pzs-viewer" / "assets").glob("index-*.js"))
    assert assets
    bundle = assets[0].read_text(encoding="utf-8", errors="replace")
    assert "odysseus-library" in bundle
    assert "library-refresh" in bundle
