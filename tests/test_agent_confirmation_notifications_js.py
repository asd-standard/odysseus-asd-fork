"""Desktop notifications for live agent confirmation cards.

The in-chat ask_user / tool-approval card remains the source of truth. These
source-structure assertions pin the notification wiring because the browser
modules are not importable in pytest.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTIFY = (ROOT / "static/js/confirmNotify.js").read_text(encoding="utf-8")
RENDERER = (ROOT / "static/js/chatRenderer.js").read_text(encoding="utf-8")
CHAT = (ROOT / "static/js/chat.js").read_text(encoding="utf-8")
COMPARE = (ROOT / "static/js/compare/stream.js").read_text(encoding="utf-8")
STYLE = (ROOT / "static/style.css").read_text(encoding="utf-8")


def test_notification_helper_uses_browser_notifications():
    assert "export function notifyConfirmation" in NOTIFY
    assert "export function closeConfirmationNotification" in NOTIFY
    assert "Notification.permission" in NOTIFY
    assert "new Notification(title" in NOTIFY
    assert "requireInteraction: true" in NOTIFY
    assert "icon: '/static/favicon.ico'" in NOTIFY
    assert "window.focus()" in NOTIFY
    assert "scrollIntoView" in NOTIFY


def test_notification_titles_cover_approvals_and_questions():
    assert "'Confirmation required'" in NOTIFY
    assert "'The assistant needs your input'" in NOTIFY
    assert "payload.kind === 'tool_approval'" in NOTIFY


def test_notification_tags_are_deduped_by_approval_or_question():
    assert "payload.approval_id" in NOTIFY
    assert "'confirm-approval-'" in NOTIFY
    assert "'confirm-question-'" in NOTIFY


def test_default_permission_uses_card_button_and_gesture_request():
    assert "export async function enableConfirmationNotifications" in NOTIFY
    assert "Notification.requestPermission()" in NOTIFY
    assert "return 'unsupported'" in NOTIFY
    assert "return 'insecure'" in NOTIFY
    assert "return 'denied'" in NOTIFY


def test_live_renderer_shows_permission_and_blocked_hints():
    assert "enableConfirmationNotifications," in RENDERER
    assert "renderOptions.notify === true" in RENDERER
    assert "🔔 Enable desktop alerts" in RENDERER
    assert "enableConfirmationNotifications(aq, card)" in RENDERER
    assert "Notification.permission === 'default'" in RENDERER
    assert "Notification.permission === 'denied'" in RENDERER
    assert "window.isSecureContext === false" in RENDERER
    assert "Desktop notifications require localhost or HTTPS." in RENDERER
    assert "Desktop notifications are blocked in your browser settings." in RENDERER
    assert "Desktop notifications are not supported in this browser." in RENDERER


def test_live_renderer_notifies_and_cleans_up():
    assert "notifyConfirmation(aq, card)" in RENDERER
    assert "closeConfirmationNotification(card)" in RENDERER
    assert "closeConfirmationNotification(node)" in RENDERER


def test_notification_controls_have_styles():
    assert ".ask-user-notify-btn" in STYLE
    assert ".ask-user-notify-hint" in STYLE


def test_history_cards_do_not_notify():
    assert (
        "renderAskUserCard(pendingAskUser, { focus: false, scroll: false });"
        in RENDERER
    )


def test_chat_and_compare_pass_notify_true():
    assert "renderAskUserCard(json.data || {}, { notify: true })" in CHAT
    assert "notify: true," in COMPARE
