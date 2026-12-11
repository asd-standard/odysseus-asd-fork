"""Library folder expansion survives refreshes.

Research/library refresh events rebuild the folder tree. The expanded-branch
set is persisted separately so refreshes, close/reopen, and page reloads do not
collapse the tree back to its roots.
"""

from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LIB = (ROOT / "static/js/documentLibrary.js").read_text(encoding="utf-8")


def test_expanded_folders_are_persisted():
    assert "DOCLIB_EXPANDED_KEY = 'doclib-expanded-folders'" in LIB
    assert "function _readExpandedFolders()" in LIB
    assert "function _saveExpandedFolders()" in LIB
    assert "let _libraryExpandedFolders = _readExpandedFolders();" in LIB


def test_toggle_updates_the_expanded_set():
    assert "_libraryExpandedFolders.add(node.id)" in LIB
    assert "_libraryExpandedFolders.delete(node.id)" in LIB
    assert "_saveExpandedFolders();" in LIB


def test_tree_render_uses_the_expanded_set():
    assert "_libraryExpandedFolders.has(node.id) ? '' : 'none'" in LIB
    assert "expanded ? '\\u25BE' : '\\u25B8'" in LIB


def test_refresh_preserves_scroll_and_prunes_stale_ids():
    assert "const scrollTop = tree.scrollTop;" in LIB
    assert "tree.scrollTop = scrollTop;" in LIB
    assert "if (!liveIds.has(id))" in LIB
    assert "_libraryExpandedFolders.delete(id);" in LIB


def test_create_and_move_reveal_the_destination_parent():
    create = LIB[LIB.index("async function folderCreate(parentId)"):]
    create = create[: create.index("async function folderRename")]
    assert "_libraryExpandedFolders.add(parentId);" in create
    move = LIB[LIB.index("async function _moveFolderTo(id, parentId)"):]
    move = move[: move.index("// Folder context menu")]
    assert "_libraryExpandedFolders.add(parentId);" in move
