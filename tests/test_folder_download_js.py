"""Library folder ⋮ menu exposes a recursive .zip download."""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIB = (ROOT / "static/js/documentLibrary.js").read_text(encoding="utf-8")


def test_folder_menu_has_download_folder_action():
    assert "label: 'Download folder'" in LIB
    assert "title: 'Download this folder and all subfolders as a .zip'" in LIB
    assert "action: () => folderDownload(node)" in LIB


def test_folder_download_calls_the_recursive_endpoint():
    assert "async function folderDownload(node)" in LIB
    assert "/api/documents/export-folder-zip" in LIB
    assert "JSON.stringify({ folder_id: node.id })" in LIB
    assert "a.download = filename" in LIB


def test_folder_download_icon_is_registered():
    assert "download:" in LIB
    assert "polyline points=\"7 10 12 15 17 10\"" in LIB
