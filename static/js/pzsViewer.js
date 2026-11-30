// static/js/pzsViewer.js
/**
 * Shared helpers for opening ZooUI scene files in the embedded
 * PzsWebVisualizer.
 *
 * `.pzs` documents are served verbatim by
 * `GET /api/document/<id>/pzs`; `.board.md` documents are compiled to PZS by
 * the same endpoint using the pure Python builder. The viewer itself is a
 * static bundle mounted at `/pzs-viewer/`.
 */

/** True for a raw PZS document. */
export function isPzsDocument(doc) {
  return /\.pzs$/i.test((doc && doc.title) || '');
}

/** True for a Markdown board source that compiles to PZS. */
export function isBoardDocument(doc) {
  return /\.board\.md$/i.test((doc && doc.title) || '');
}

/** True for any document the scene viewer can display. */
export function isSceneDocument(doc) {
  return isPzsDocument(doc) || isBoardDocument(doc);
}

/**
 * Build the viewer URL for a document.
 *
 * @param {{id: string, title?: string}} doc
 * @param {string} apiBase - Usually `window.location.origin`.
 * @returns {string}
 */
export function pzsViewerUrl(doc, apiBase) {
  const base = (apiBase || window.location.origin || '').replace(/\/$/, '');
  const viewer = new URL('/pzs-viewer/', window.location.origin);
  viewer.searchParams.set('pzsUrl', `${base}/api/document/${encodeURIComponent(doc.id)}/pzs`);
  viewer.searchParams.set('saveUrl', `${base}/api/document/${encodeURIComponent(doc.id)}/pzs`);
  viewer.searchParams.set('title', (doc && doc.title) || 'scene.pzs');
  return viewer.toString();
}

/**
 * Open a document in a new PzsWebVisualizer tab.
 *
 * Falls back to navigating the current tab if the popup is blocked (for
 * example when a document link is opened from chat after an `await`).
 *
 * @param {{id: string, title?: string}} doc
 * @param {string} apiBase - Usually `window.location.origin`.
 * @returns {boolean} true when a new tab was opened.
 */
export function openPzsViewer(doc, apiBase) {
  const url = pzsViewerUrl(doc, apiBase);
  const win = window.open(url, '_blank');
  if (win) {
    try {
      win.opener = null;
    } catch (_) {
      // Cross-origin/hardened windows may reject the assignment; the viewer is
      // same-origin, so this is only a defensive guard.
    }
    return true;
  }
  window.location.assign(url);
  return false;
}
