import { useState, useRef, useEffect } from "react";
import { useLocation, Link } from "wouter";
import { AnimatePresence, motion } from "framer-motion";
import { Minus, Send, RotateCcw } from "lucide-react";
import { useLanguage } from "@/lib/i18n/context";
import { useConciergeConversation } from "@/hooks/use-concierge-conversation";
import { useConciergeWidgetOpen } from "@/lib/concierge-widget-context";
import { SuggestedProductCards } from "@/components/layout/suggested-products";
import { ChatDebugPanel } from "@/components/layout/chat-debug-panel";
import { DebugPrompts } from "@/components/layout/debug-prompts";
import { revealInScroller } from "@/lib/reveal-in-scroller";
import { useReplyAnchoredScroll } from "@/lib/use-reply-scroll";
import { ChatQuotaLine } from "@/components/layout/chat-quota";

export function ConciergeWidget() {
  const { t } = useLanguage();
  const [location] = useLocation();
  const { open, setOpen } = useConciergeWidgetOpen();
  const [input, setInput] = useState("");
  const [expandedDebug, setExpandedDebug] = useState<Set<string>>(new Set());
  const {
    messages,
    isTyping,
    debugMode,
    setDebugMode,
    messagesLeft,
    messageLimit,
    unlimited,
    outOfMessages,
    maxMessageChars,
    handleSend: sendMessage,
    handleNewConversation: resetConversation,
    suggestedPrompts,
    debugPrompts,
  } = useConciergeConversation();

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const messagesContentRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const debugToggledAtRef = useRef(0);   // unfolding a debug panel must not pin the list to the bottom

  useEffect(() => {
    if (open) {
      setTimeout(() => inputRef.current?.focus(), 300);
    }
  }, [open]);

  // A new reply opens at its beginning (not at its end and the suggestions); while waiting, follow the bottom.
  useReplyAnchoredScroll({ containerRef: messagesContainerRef, contentRef: messagesContentRef, messages, isTyping,
    active: open, debugToggledAtRef });

  const handleSend = () => {
    const text = input.trim();
    if (!text) return;
    sendMessage(text);
    setInput("");
  };

  const handleNewConversation = () => {
    resetConversation();
    setInput("");
    setExpandedDebug(new Set());
  };

  const toggleDebugPanel = (id: string) => {
    const opening = !expandedDebug.has(id);
    debugToggledAtRef.current = Date.now();
    setExpandedDebug((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
    if (opening) {
      // after the panel has rendered open: show it, keeping its top in view
      requestAnimationFrame(() => requestAnimationFrame(() =>
        revealInScroller(messagesContainerRef.current,
          messagesContainerRef.current?.querySelector(`[data-debug-id="${id}"]`) ?? null)));
    }
  };

  // The showcase is public, while live concierge calls are protected by the
  // application access gate. Keep the static case study request-free.
  if (location === "/concierge" || location === "/showcase") return null;

  return (
    <div className="fixed bottom-4 right-4 sm:bottom-6 sm:right-6 z-50 flex flex-col items-end gap-3 max-w-[calc(100vw-2rem)]">
      <AnimatePresence>
        {open && (
          <motion.div
            key="panel"
            initial={{ opacity: 0, y: 16, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 12, scale: 0.97 }}
            transition={{ duration: 0.3, ease: [0.25, 0.46, 0.45, 0.94] }}
            className="w-[384px] max-w-full h-[min(520px,78dvh)] bg-[hsl(30,3%,6%)] border border-white/10 flex flex-col shadow-2xl"
          >
            {/* Panel header */}
            <div className="flex items-center justify-between px-5 py-4 border-b border-white/5">
              <div>
                <div className="text-[12px] tracking-[0.3em] uppercase text-primary/60 mb-0.5">
                  Clockwise
                </div>
                <div
                  className="text-[15px] text-foreground/90"
                  style={{ fontFamily: '"Cinzel", serif' }}
                >
                  {t.concierge.title}
                </div>
              </div>
              <div className="flex items-center gap-3">
                <button
                  type="button"
                  onClick={handleNewConversation}
                  title={t.concierge.newConversation}
                  className="flex items-center gap-1 text-muted-foreground/50 hover:text-primary transition-colors"
                >
                  <RotateCcw className="w-3 h-3" />
                  <span className="text-[11px] tracking-widest uppercase">{t.concierge.newConversationShort}</span>
                </button>
                <Link
                  href="/concierge"
                  className="text-[12px] tracking-[0.25em] uppercase text-muted-foreground/50 hover:text-primary transition-colors"
                  onClick={() => setOpen(false)}
                >
                  {t.concierge.widgetFullSession}
                </Link>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  aria-label={t.concierge.widgetClose}
                  title={t.concierge.widgetClose}
                  className="text-muted-foreground/40 hover:text-foreground transition-colors"
                >
                  <Minus className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            {/* Debug toggle */}
            <label className="flex items-center gap-2 px-5 pt-3 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={debugMode}
                onChange={(e) => setDebugMode(e.target.checked)}
                className="w-3 h-3 accent-[hsl(38,55%,55%)]"
              />
              <span className="text-[11px] tracking-[0.25em] uppercase text-muted-foreground/50">
                {t.concierge.debugMode}
              </span>
            </label>

            {/* Messages */}
            <div ref={messagesContainerRef} className="flex-1 overflow-y-auto px-5 py-4">
            <div ref={messagesContentRef} className="space-y-5">
              {messages.map((msg) => (
                <div key={msg.id} data-msg-id={msg.id}>
                  {msg.role === "concierge" ? (
                    <div className="space-y-2">
                      <div className="border-l border-primary/30 pl-3 text-[15px] leading-relaxed text-foreground/75 font-light">
                        {msg.content}
                      </div>
                      {msg.suggestedProducts && msg.suggestedProducts.length > 0 && (
                        <SuggestedProductCards products={msg.suggestedProducts} compact />
                      )}
                      {msg.requiresSignIn && (
                        <Link
                          href="/account"
                          className="inline-flex items-center gap-1.5 text-[12px] tracking-widest uppercase text-primary hover:text-primary/80 border border-primary/40 hover:border-primary px-3 py-1.5 transition-colors"
                        >
                          {t.concierge.signInCta} →
                        </Link>
                      )}
                      {msg.debug && (
                        <div data-debug-id={msg.id}>
                          <ChatDebugPanel
                            debug={msg.debug}
                            expanded={expandedDebug.has(msg.id)}
                            onToggle={() => toggleDebugPanel(msg.id)}
                          />
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="text-right">
                      <div className="text-[11px] tracking-[0.3em] uppercase text-foreground/30 mb-2">
                        {t.concierge.you}
                      </div>
                      <div
                        className="text-[15px] leading-relaxed text-foreground/60 italic"
                        style={{ fontFamily: '"Cormorant Garamond", serif' }}
                      >
                        {msg.content}
                      </div>
                    </div>
                  )}
                </div>
              ))}

              {isTyping && (
                <div>
                  <div className="text-[11px] tracking-[0.3em] uppercase text-primary/50 mb-2">
                    Concierge
                  </div>
                  <div className="border-l border-primary/30 pl-3">
                    <span className="text-primary text-xl animate-pulse leading-none">
                      —
                    </span>
                  </div>
                </div>
              )}

              {suggestedPrompts.length > 0 && (
                <div className="flex flex-col items-start gap-2 pt-1">
                  {suggestedPrompts.map((prompt) => (
                    <button
                      key={prompt}
                      type="button"
                      onClick={() => sendMessage(prompt)}
                      className="text-left text-[13px] leading-snug text-foreground/60 hover:text-primary border border-white/10 hover:border-primary/30 rounded-sm px-3 py-1.5 transition-colors"
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              )}

              <DebugPrompts prompts={debugPrompts} onSend={sendMessage} />

              <div ref={messagesEndRef} />
            </div>
            </div>

            {/* Input */}
            <div className="border-t border-white/5 px-5 py-4">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  handleSend();
                }}
                className="flex items-center gap-3"
              >
                <input
                  ref={inputRef}
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  placeholder={outOfMessages ? t.concierge.quotaReached : t.concierge.widgetInputPlaceholder}
                  maxLength={maxMessageChars}
                  disabled={isTyping || outOfMessages}
                  className="flex-1 bg-transparent border-b border-white/15 focus:border-primary/40 outline-none text-[15px] font-light text-foreground/80 placeholder:text-muted-foreground/30 py-1 transition-colors"
                />
                <button
                  type="submit"
                  disabled={!input.trim() || isTyping || outOfMessages}
                  className="text-primary/60 hover:text-primary disabled:text-muted-foreground/20 transition-colors shrink-0"
                >
                  <Send className="w-3.5 h-3.5" />
                </button>
              </form>
              <ChatQuotaLine
                messagesLeft={messagesLeft}
                messageLimit={messageLimit}
                unlimited={unlimited}
                outOfMessages={outOfMessages}
                inputLength={input.length}
                maxMessageChars={maxMessageChars}
                className="mt-2"
              />
              <p className="text-[11px] tracking-[0.2em] uppercase text-muted-foreground/25 mt-3">
                {t.concierge.widgetDisclaimer}
              </p>
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Trigger button */}
      <motion.button
        onClick={() => setOpen(!open)}
        whileHover={{ scale: 1.03 }}
        whileTap={{ scale: 0.97 }}
        transition={{ duration: 0.15 }}
        className="flex items-center gap-3 bg-[hsl(30,3%,7%)] border border-white/10 hover:border-primary/30 px-6 py-4 transition-colors group shadow-xl"
      >
        <div className="w-2 h-2 rounded-full bg-primary/70 group-hover:bg-primary transition-colors" />
        <span
          className="text-[13px] tracking-[0.2em] uppercase text-foreground/80 group-hover:text-foreground transition-colors"
          style={{ fontFamily: '"Cinzel", serif' }}
        >
          {open ? t.concierge.widgetClose : t.concierge.widgetOpen}
        </span>
      </motion.button>
    </div>
  );
}
