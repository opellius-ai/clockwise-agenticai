import { useEffect, useRef, type MutableRefObject, type RefObject } from "react";
import { DEBUG_TOGGLE_QUIET_MS } from "@/lib/reveal-in-scroller";

/** Scroll a container so that an element's top sits `margin` px below the container's top (clamped by the browser at the end). */
export function alignTopInScroller(container: HTMLElement, el: Element, margin = 8, behavior: ScrollBehavior = "smooth"): void {
  const box = container.getBoundingClientRect();
  const r = el.getBoundingClientRect();
  container.scrollTo({ top: Math.max(0, container.scrollTop + (r.top - box.top) - margin), behavior });
}

/**
 * Chat scrolling: a new reply opens at its beginning, not at its end.
 * - While waiting (the visitor's own message, the typing indicator), the list follows the bottom.
 * - When a reply arrives, the prompt it answers is brought to the top of the list, the reply's start below
 *   it, and the list stays anchored there while
 *   content below it grows (product thumbnails loading, suggested prompts appearing): the visitor reads
 *   from the start and scrolls down themselves.
 * Message wrappers carry `data-msg-id`. `active` is false while the list is not rendered (the widget
 * closed); reopening jumps (no animation) to the latest reply's start.
 */
export function useReplyAnchoredScroll(opts: {
  containerRef: RefObject<HTMLElement | null>;
  contentRef: RefObject<HTMLElement | null>;
  messages: { id: string; role: string }[];
  isTyping: boolean;
  active: boolean;
  debugToggledAtRef: MutableRefObject<number>;   // a debug panel just unfolded: leave the scroll alone
}): void {
  const { containerRef, contentRef, messages, isTyping, active, debugToggledAtRef } = opts;
  const followBottom = useRef(true);
  const firstPass = useRef(true);

  useEffect(() => {
    if (!active) {
      firstPass.current = true;
      return;
    }
    const container = containerRef.current;
    if (!container) return;
    const behavior: ScrollBehavior = firstPass.current ? "auto" : "smooth";
    firstPass.current = false;
    const last = messages[messages.length - 1];
    if (isTyping || !last || last.role === "user") {
      followBottom.current = true;
      container.scrollTo({ top: container.scrollHeight, behavior });
      return;
    }
    followBottom.current = false;
    // The visitor's prompt, then the top of the reply: anchor on the prompt the reply answers
    // (the reply itself when there is none, e.g. the welcome message).
    const prompt = messages.length >= 2 && messages[messages.length - 2].role === "user"
      ? messages[messages.length - 2] : null;
    const anchorId = (prompt ?? last).id;
    // after the reply has rendered
    requestAnimationFrame(() => {
      const el = container.querySelector(`[data-msg-id="${CSS.escape(anchorId)}"]`);
      if (el) alignTopInScroller(container, el, 8, behavior);
    });
  }, [messages, isTyping, active, containerRef]);

  // Content that grows after the effect above (thumbnails, suggestions): keep following the bottom only while
  // waiting; an anchored reply stays where it is (content grows below it, so its top does not move).
  useEffect(() => {
    if (!active) return;
    const container = containerRef.current;
    const content = contentRef.current;
    if (!container || !content) return;
    const observer = new ResizeObserver(() => {
      if (Date.now() - debugToggledAtRef.current < DEBUG_TOGGLE_QUIET_MS) return;
      if (followBottom.current) container.scrollTop = container.scrollHeight;
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, [active, containerRef, contentRef, debugToggledAtRef]);
}
