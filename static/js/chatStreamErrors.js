/** Build a terminal stream error while preserving provider-supplied text. */
export function createTerminalStreamError(payload = {}) {
  const rawError = payload.error;
  const message = (
    payload.text
    || (typeof rawError === 'string' ? rawError : rawError?.message)
    || `Error ${payload.status || 'unknown'}`
  );
  const error = new Error(message);
  error.name = 'TerminalStreamError';
  error.terminalStreamError = true;
  error.status = payload.status;
  return error;
}

/**
 * True only when the provider clearly says the selected model cannot use
 * tools/functions.
 *
 * This must stay narrow: ordinary approval, auth, quota, timeout, policy, and
 * network failures are not evidence of a model capability problem. A stale
 * tool approval, for example, arrives as "This tool approval is invalid,
 * expired..." — switching the whole composer to Chat because it contains the
 * word "tool" is wrong and loses the user's Agent-mode context.
 */
export function isUnsupportedToolError(message) {
  const text = String(message || '').toLowerCase().trim();
  if (!text) return false;
  // Failure classes that are never model-capability errors.
  if (/\b(?:tool[ _-]?approval|approvals?|approve|approved|approval_id)\b/.test(text)) return false;
  if (/\b(?:auth(?:entication|orization)?|unauthori[sz]ed|forbidden|api[ _-]?key|invalid key)\b/.test(text)) return false;
  if (/\b(?:rate[ _-]?limit|quota|too many requests|timeout|timed out|network|connection|stream|socket|econn|eof)\b/.test(text)) return false;
  if (/\b(?:expired|invalid|not allowed|disabled|policy|plan mode)\b/.test(text)) return false;
  // Explicit provider/model capability wording only.
  return (
    /\b(?:model|provider|endpoint|server)\b.{0,120}\b(?:does not|doesn't|did not|do not|don't|cannot|can't|not)\s+support\b.{0,80}\b(?:tools?|functions?)/.test(text)
    || /\b(?:tools?|functions?)[ _-]?(?:calls?|calling|use)\b.{0,80}\b(?:not\s+supported|unsupported)\b/.test(text)
    || /\b(?:tools?|functions?)\s+(?:are\s+)?not\s+supported\b/.test(text)
    || /\bunsupported\b.{0,60}\b(?:tools?|functions?)\b/.test(text)
    || /\bno\b.{0,40}\b(?:native\s+)?(?:tools?|functions?)\s+support\b/.test(text)
  );
}

/** Only connection-class stream failures are safe to resubmit automatically. */
export function isRecoverableStreamError(error) {
  if (!error || error.terminalStreamError || error.name === 'TerminalStreamError') return false;
  if (error.name === 'TypeError') return true;
  const message = (error.message || '').toLowerCase();
  if (/\btool\b|unsupported|json|parse|\b4\d\d\b|\b5\d\d\b/.test(message)) return false;
  return /network|fetch|connection|reset|closed|aborted|stream|tim(?:e|ed)\s?out|econn|eof/.test(message);
}
