/**
 * Bring an element that just grew (an unfolded debug panel) into view inside
 * a scroll container, without ever hiding its top: scroll down only as far as
 * needed, and never past the point where the element's top reaches the top.
 */
export function revealInScroller(container: HTMLElement | null, el: Element | null, margin = 8): void {
  if (!container || !el) return;
  const box = container.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  if (r.top < box.top) {
    container.scrollBy({ top: r.top - box.top - margin, behavior: "smooth" });
    return;
  }
  const hiddenBelow = r.bottom - box.bottom;
  if (hiddenBelow <= 0) return;
  const roomAbove = r.top - box.top - margin;
  const by = Math.max(0, Math.min(hiddenBelow + margin, roomAbove));
  if (by > 0) container.scrollBy({ top: by, behavior: "smooth" });
}

/** How long after a debug panel is toggled the list's "pin to bottom" stays off. */
export const DEBUG_TOGGLE_QUIET_MS = 500;
