"""Pin tab-scoped Agent/Chat mode and the unsupported-tools classifier.

The mode used to live only in localStorage, so an idle tab that reloaded (or
another tab) could silently change the composer. It also used a broad
`includes('tool')` check that misread an expired tool-approval error as a model
capability failure. These tests execute the real JS helpers under node and pin
the narrow source contracts used by chat.js/app.js.
"""

import json
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parent.parent
_HAS_NODE = shutil.which("node") is not None

_CHAT = (_REPO / "static/js/chat.js").read_text(encoding="utf-8")
_STREAM = (_REPO / "static/js/chatStream.js").read_text(encoding="utf-8")
_APP = (_REPO / "static/app.js").read_text(encoding="utf-8")
_STORAGE = (_REPO / "static/js/storage.js").read_text(encoding="utf-8")
_ERRORS = (_REPO / "static/js/chatStreamErrors.js").read_text(encoding="utf-8")
_APPROVALS = (_REPO / "src/tool_approvals.py").read_text(encoding="utf-8")


def _run_node(script: str):
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=_REPO,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
    assert lines, "node produced no stdout"
    return json.loads(lines[-1])


@pytest.mark.skipif(not _HAS_NODE, reason="node binary not on PATH")
def test_unsupported_tool_classifier_rejects_approval_and_runtime_errors():
    script = textwrap.dedent(
        """
        const { isUnsupportedToolError } = await import('./static/js/chatStreamErrors.js');
        const cases = {
          expired_approval: 'This tool approval is invalid, expired, or belongs to another thread.',
          invalid_approval: 'Invalid tool approval decision.',
          unconsumed_approval: 'This tool approval could not be consumed.',
          plan_mode_approval: 'Tool approvals cannot be consumed while plan mode is active.',
          auth: 'Authentication Fails, Your api key is invalid',
          timeout: 'Request timed out while waiting for the provider',
          quota: 'Rate limit exceeded',
          network: 'fetch failed: ECONNRESET',
          images_only: 'This model does not support images',
          unsupported_tools: 'This model does not support tool calls.',
          unsupported_plural: 'Tools are not supported by this endpoint.',
          unsupported_functions: 'Function calling is not supported by this model.',
          unsupported_generic: 'Unsupported tools for the selected endpoint.',
        };
        const out = {};
        for (const [key, value] of Object.entries(cases)) {
          out[key] = isUnsupportedToolError(value);
        }
        console.log(JSON.stringify(out));
        """
    )
    result = _run_node(script)
    for key in (
        "expired_approval",
        "invalid_approval",
        "unconsumed_approval",
        "plan_mode_approval",
        "auth",
        "timeout",
        "quota",
        "network",
        "images_only",
    ):
        assert result[key] is False, key
    for key in ("unsupported_tools", "unsupported_plural", "unsupported_functions", "unsupported_generic"):
        assert result[key] is True, key


@pytest.mark.skipif(not _HAS_NODE, reason="node binary not on PATH")
def test_chat_mode_is_tab_scoped_with_agent_default():
    script = textwrap.dedent(
        """
        const local = new Map();
        const session = new Map();
        const make = (map) => ({
          getItem: (k) => map.has(k) ? map.get(k) : null,
          setItem: (k, v) => map.set(k, String(v)),
          removeItem: (k) => map.delete(k),
          clear: () => map.clear(),
        });
        globalThis.localStorage = make(local);
        globalThis.sessionStorage = make(session);
        const { default: Storage } = await import('./static/js/storage.js');
        const out = {};

        // No stored state at all -> Agent (matches the initial markup).
        out.empty = Storage.loadChatMode();

        // Global value is only the new-tab default.
        local.set('odysseus-toggles', JSON.stringify({ mode: 'chat' }));
        out.globalFallback = Storage.loadChatMode();

        // This tab's value wins over the global default.
        session.set('odysseus-chat-mode-tab', 'agent');
        out.tabWins = Storage.loadChatMode();

        // Invalid tab/global values do not leak into the composer.
        session.set('odysseus-chat-mode-tab', 'research');
        local.set('odysseus-toggles', JSON.stringify({ mode: 'bogus' }));
        out.invalidFallsBack = Storage.loadChatMode();

        // Automatic changes stay tab-local.
        local.set('odysseus-toggles', JSON.stringify({ mode: 'agent' }));
        session.delete('odysseus-chat-mode-tab');
        Storage.saveChatMode('chat', { persistGlobal: false });
        out.autoTab = Storage.loadChatMode();
        out.autoGlobal = JSON.parse(local.get('odysseus-toggles')).mode;

        // Explicit user choice updates the global default too.
        Storage.saveChatMode('agent', { persistGlobal: true });
        out.userTab = Storage.loadChatMode();
        out.userGlobal = JSON.parse(local.get('odysseus-toggles')).mode;

        console.log(JSON.stringify(out));
        """
    )
    result = _run_node(script)
    assert result == {
        "empty": "agent",
        "globalFallback": "chat",
        "tabWins": "agent",
        "invalidFallsBack": "agent",
        "autoTab": "chat",
        "autoGlobal": "agent",
        "userTab": "agent",
        "userGlobal": "agent",
    }


def test_mode_state_has_one_tab_scoped_source_of_truth():
    assert "CHAT_MODE_TAB: 'odysseus-chat-mode-tab'" in _STORAGE
    assert "export function loadChatMode()" in _STORAGE
    assert "export function saveChatMode(mode, { persistGlobal = false } = {})" in _STORAGE
    # Send paths use the tab mode, not the global toggle value.
    assert "Storage.loadChatMode()" in _CHAT
    assert "Storage.loadChatMode()" in _APP
    assert "(loadToggleState().mode || 'chat')" not in _APP
    # User clicks update the new-tab default; automatic writers stay local.
    assert "persistGlobal: true" in _APP
    assert "source: 'ai'" in _STREAM
    assert "source: 'unsupported-tools'" in _CHAT


def test_expired_approval_never_switches_mode_or_lies_about_the_model():
    assert "errText.includes('tool')" not in _CHAT
    assert "errText.includes('auto')" not in _CHAT
    assert "isUnsupportedToolError(errText)" in _CHAT
    assert "!approvalForSend" in _CHAT
    assert "res.status >= 400" in _CHAT
    assert "res.status < 500" in _CHAT
    assert "res.status !== 401" in _CHAT
    assert "res.status !== 403" in _CHAT
    assert "approvalForSend && res.status === 409" in _CHAT
    assert "Nothing was executed. Ask the agent to retry the action." in _CHAT
    # The real server text is no longer replaced with a model-capability claim.
    assert "errText = 'This model doesn\\'t support agent tools" not in _CHAT
    assert "errText += '\\n\\nThis model doesn\\'t support agent tools" in _CHAT


def test_approval_cards_stay_valid_for_thirty_minutes():
    assert "DEFAULT_APPROVAL_TTL_SECONDS = 30 * 60" in _APPROVALS


def test_classifier_is_exported_from_the_shared_error_module():
    assert "export function isUnsupportedToolError(message)" in _ERRORS
