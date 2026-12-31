/**
 * Captures the current cursor or selection range from an input/textarea
 * before starting a voice recording session.
 */
export function captureVoiceSelection(el, currentText = '') {
  const text = String(currentText || '');
  const hasSelection = el && typeof el.selectionStart === 'number' && typeof el.selectionEnd === 'number';
  const start = hasSelection ? el.selectionStart : text.length;
  const end = hasSelection ? el.selectionEnd : text.length;
  return {
    prefix: text.slice(0, start),
    suffix: text.slice(end),
    originalText: text,
  };
}

/**
 * Inserts or replaces only the selected range with the spoken segment,
 * keeping text before and after untouched and returning the new cursor index.
 */
export function spliceVoiceSegment(range, segment) {
  const safeRange = range || { prefix: '', suffix: '', originalText: '' };
  const rawSeg = String(segment || '').trim();
  if (!rawSeg) {
    const fallback = safeRange.originalText || '';
    return { text: fallback, cursorPos: fallback.length };
  }

  const prefix = safeRange.prefix || '';
  const suffix = safeRange.suffix || '';

  const needsLeadingSpace = prefix.length > 0 && !/\s$/.test(prefix);
  const inserted = (needsLeadingSpace ? ' ' : '') + rawSeg;

  const startsWithSpaceOrPunct = /^\s|^[.,!?;:।]/.test(suffix);
  const needsTrailingSpace = suffix.length > 0 && !startsWithSpaceOrPunct && !/\s$/.test(inserted);

  const text = prefix + inserted + (needsTrailingSpace ? ' ' : '') + suffix;
  const cursorPos = prefix.length + inserted.length;
  return { text, cursorPos };
}

/**
 * Restores focus and moves the caret to the end of the inserted voice segment.
 */
export function setCaretPosition(el, cursorPos) {
  if (!el || typeof cursorPos !== 'number') return;
  const apply = () => {
    try {
      el.focus();
      el.setSelectionRange(cursorPos, cursorPos);
    } catch {
      // ignore if element unmounted or non-selectable
    }
  };
  if (typeof window !== 'undefined' && typeof window.requestAnimationFrame === 'function') {
    window.requestAnimationFrame(apply);
  } else {
    apply();
  }
}
