// static/js/confirmNotify.js
//
// Desktop notification for an agent confirmation card (tool approval or
// ask_user). The in-chat card is still the source of truth; this surfaces the
// same request in the OS notification centre.

function _questionHash(text) {
  let hash = 0;
  const value = String(text || '');
  for (let i = 0; i < value.length; i++) {
    hash = ((hash << 5) - hash + value.charCodeAt(i)) | 0;
  }
  return Math.abs(hash).toString(36);
}

function _notificationTag(payload) {
  if (payload && payload.approval_id) {
    return 'confirm-approval-' + String(payload.approval_id);
  }
  return 'confirm-question-' + _questionHash(payload && payload.question);
}

function _show(payload, card) {
  if (typeof Notification === 'undefined') return null;
  if (window.isSecureContext === false) return null;
  if (Notification.permission !== 'granted') return null;
  if (!payload || !payload.question) return null;
  if (card && !card.isConnected) return null;

  const isApproval = payload.kind === 'tool_approval';
  const title = isApproval
    ? 'Confirmation required'
    : 'The assistant needs your input';
  const body = String(payload.question || '').trim();
  if (!body) return null;

  let notification;
  try {
    notification = new Notification(title, {
      body,
      tag: _notificationTag(payload),
      icon: '/static/favicon.ico',
      requireInteraction: true,
    });
  } catch (_) {
    return null;
  }

  if (card) {
    try { card._confirmationNotification = notification; } catch (_) {}
  }

  notification.onclick = () => {
    try { window.focus(); } catch (_) {}
    try {
      if (card && card.isConnected) {
        card.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }
    } catch (_) {}
    try { notification.close(); } catch (_) {}
  };

  return notification;
}

/** Notify the desktop about a live agent confirmation card. */
export function notifyConfirmation(payload, card = null) {
  if (!payload || !payload.question) return null;
  if (typeof Notification === 'undefined') return null;
  if (Notification.permission !== 'granted') return null;
  return _show(payload, card);
}

/**
 * Request notification permission from a user gesture and notify for the
 * current card if it is granted.
 *
 * Returns 'granted' | 'denied' | 'default' | 'unsupported' | 'insecure'.
 */
export async function enableConfirmationNotifications(payload, card = null) {
  if (typeof Notification === 'undefined') return 'unsupported';
  if (window.isSecureContext === false) return 'insecure';
  if (Notification.permission === 'granted') {
    _show(payload, card);
    return 'granted';
  }
  if (Notification.permission === 'denied') return 'denied';
  try {
    const result = await Notification.requestPermission();
    if (result === 'granted') {
      _show(payload, card);
      return 'granted';
    }
    return result === 'denied' ? 'denied' : 'default';
  } catch (_) {
    return 'default';
  }
}

/** Close the desktop notification associated with a card, if any. */
export function closeConfirmationNotification(card) {
  if (!card) return;
  const notification = card._confirmationNotification;
  if (!notification) return;
  try { notification.close(); } catch (_) {}
  try { delete card._confirmationNotification; } catch (_) {}
}
