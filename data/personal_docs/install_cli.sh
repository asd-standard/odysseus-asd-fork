#!/usr/bin/env bash
set -euo pipefail

# Install userspace symlinks for the ZooUI PZS helpers.
#
# Usage:
#   ./install_cli.sh              # install into ${XDG_BIN_HOME:-~/.local/bin}
#   ./install_cli.sh /some/bin    # install into a specific directory
#
# The symlinks point back into this repository, so re-run after moving it.

HERE="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BIN_DIR="${1:-${XDG_BIN_HOME:-$HOME/.local/bin}}"

mkdir -p "$BIN_DIR"

install_one() {
    local src="$1"
    local name="$2"
    if [[ ! -f "$src" ]]; then
        echo "error: missing $src" >&2
        return 1
    fi
    chmod +x "$src"
    ln -sfn "$src" "$BIN_DIR/$name"
    echo "installed $BIN_DIR/$name -> $src"
}

install_one "$HERE/pzs_parser.py" "pzs_parser"
install_one "$HERE/pzs_from_outline.py" "pzs_from_outline"
install_one "$HERE/pzs_board_parser.py" "pzs_board_parser"

case ":$PATH:" in
    *":$BIN_DIR:"*) ;;
    *)
        echo
        echo "warning: $BIN_DIR is not on PATH; add it to your shell profile." >&2
        ;;
esac

echo
echo "Try:"
echo "  pzs_board_parser <slug>.board.md"
echo "  pzs_from_outline <slug>.board.md"
echo "  pzs_parser <slug>.pzs --verbose"
