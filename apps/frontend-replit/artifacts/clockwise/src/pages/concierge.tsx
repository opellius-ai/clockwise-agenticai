import { useState, useRef, useEffect } from "react";
import { useLocation, useSearchParams, Link } from "wouter";
import { motion } from "framer-motion";
import { Switch } from "@/components/ui/switch";
import { useLanguage } from "@/lib/i18n/context";
import { useConciergeConversation } from "@/hooks/use-concierge-conversation";
import { useConciergeWidgetOpen } from "@/lib/concierge-widget-context";
import { SuggestedProductCards } from "@/components/layout/suggested-products";
import { ChatDebugPanel } from "@/components/layout/chat-debug-panel";
import { DebugPrompts } from "@/components/layout/debug-prompts";
import { revealInScroller } from "@/lib/reveal-in-scroller";
import { useReplyAnchoredScroll } from "@/lib/use-reply-scroll";
import { ChatQuotaLine } from "@/components/layout/chat-quota";
import { RotateCcw, Minimize2 } from "lucide-react";

export default function Concierge() {
  const { t } = useLanguage();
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
    handleSend,
    handleNewConversation: resetConversation,
    suggestedPrompts,
    debugPrompts,
  } = useConciergeConversation();

  const { setOpen: setWidgetOpen } = useConciergeWidgetOpen();
  const [input, setInput] = useState("");
  const [expandedDebug, setExpandedDebug] = useState<Set<string>>(new Set());

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const messagesContainerRef = useRef<HTMLDivElement>(null);
  const messagesContentRef = useRef<HTMLDivElement>(null);
  const debugToggledAtRef = useRef(0);   // unfolding a debug panel must not pin the list to the bottom
  // Plain useLocation() returns only the pathname in wouter v3, never the
  // query string — useSearchParams() is wouter's own hook for reading it.
  const [, setLocation] = useLocation();
  const [searchParams] = useSearchParams();
  const productId = searchParams.get("product");
  const orderNumber = searchParams.get("order");

  // A new reply opens at its beginning (not at its end and the suggestions); while waiting, follow the bottom.
  useReplyAnchoredScroll({ containerRef: messagesContainerRef, contentRef: messagesContentRef, messages, isTyping,
    active: true, debugToggledAtRef });

  useEffect(() => {
    if (productId && messages.length === 1) {
      handleSend(t.concierge.productInquiry(productId));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [productId]);

  // Leaving this page by any route — a nav link, browser back, a product
  // link, not just the explicit "Switch to Widget" button — should hand the
  // conversation off to the floating widget rather than just dropping it.
  // Wouter unmounts this component whenever a different route matches, so an
  // unmount cleanup covers every departure path in one place.
  useEffect(() => {
    return () => setWidgetOpen(true);
  }, [setWidgetOpen]);

  // Arriving from "Ask Concierge about this order" (account.tsx) swaps the
  // usual rotating suggestions for order-specific questions, without
  // auto-sending anything — the visitor picks one. suggestedPrompts.length
  // already encodes the hook's visibility gating (hidden while typing or
  // mid-turn); reuse that instead of re-deriving it here.
  const displayedPrompts = orderNumber && suggestedPrompts.length > 0
    ? t.concierge.orderSuggestedPrompts
    : suggestedPrompts;

  const sendSuggestedPrompt = (prompt: string) => {
    handleSend(orderNumber ? `${prompt}${t.concierge.orderPromptSuffix(orderNumber)}` : prompt);
  };

  const submitInput = () => {
    if (!input.trim()) return;
    handleSend(input);
    setInput("");
  };

  const handleNewConversation = () => {
    resetConversation();
    setInput("");
    setExpandedDebug(new Set());
  };

  const handleSwitchToWidget = () => {
    if (window.history.length > 1) {
      window.history.back();
    } else {
      setLocation("/");
    }
  };

  const toggleDebugPanel = (id: string) => {
    const opening = !expandedDebug.has(id);
    debugToggledAtRef.current = Date.now();
    setExpandedDebug(prev => {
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

  const containerVariants: any = {
    initial: { opacity: 0, y: 16 },
    animate: { 
      opacity: 1, 
      y: 0,
      transition: { duration: 0.7, ease: [0.25, 0.46, 0.45, 0.94] }
    }
  };

  return (
    <motion.div 
      initial="initial"
      animate="animate"
      variants={containerVariants}
      className="container mx-auto px-4 md:px-8 lg:px-16 max-w-5xl h-[calc(100dvh-64px)] flex flex-col py-3 md:py-4"
    >
      <div className="text-left mb-3 shrink-0">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 sm:gap-6">
          <div className="flex items-baseline gap-3">
            <h1 className="font-display text-lg md:text-xl text-foreground">{t.concierge.title}</h1>
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2 sm:gap-x-6 shrink-0">
            <button
              type="button"
              onClick={handleSwitchToWidget}
              className="flex items-center gap-2 text-[12px] tracking-widest uppercase text-foreground/70 hover:text-foreground transition-colors"
            >
              <Minimize2 className="w-3 h-3" />
              {t.concierge.switchToWidget}
            </button>
            <button
              type="button"
              onClick={handleNewConversation}
              className="flex items-center gap-2 text-[12px] tracking-widest uppercase text-foreground/70 hover:text-foreground transition-colors"
            >
              <RotateCcw className="w-3 h-3" />
              {t.concierge.newConversation}
            </button>
            <label className="flex items-center gap-3 cursor-pointer">
              <span className="text-[12px] tracking-widest uppercase text-foreground/70">{t.concierge.debugMode}</span>
              <Switch checked={debugMode} onCheckedChange={setDebugMode} />
            </label>
          </div>
        </div>
        <div className="w-20 h-px bg-primary/50 mt-3" />
      </div>

      <div className="flex-1 min-h-0 flex flex-col overflow-hidden relative border-t border-white/5 pt-3">
        <div ref={messagesContainerRef} className="flex-1 min-h-0 overflow-y-auto pr-4 scroll-smooth relative z-0 mb-3">
        <div ref={messagesContentRef} className="space-y-12">
          {messages.map((msg) => (
            <div key={msg.id} data-msg-id={msg.id} className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className="max-w-2xl w-full">
                <div className={`text-[12px] tracking-widest uppercase mb-2 font-medium ${msg.role === "user" ? "text-foreground/60 text-right" : "text-primary/80"}`}>
                  {msg.role === "user" ? t.concierge.you : "CLOCKWISE"}
                </div>
                {msg.role === "user" ? (
                  <div className="font-serif italic text-foreground/90 text-right text-base leading-relaxed" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                    {msg.content}
                  </div>
                ) : (
                  <div className="space-y-6">
                    <div className="font-sans text-foreground/95 border-l-2 border-primary/40 pl-5 text-base leading-relaxed">
                      {msg.content}
                    </div>

                    {msg.suggestedProducts && msg.suggestedProducts.length > 0 && (
                      <SuggestedProductCards products={msg.suggestedProducts} />
                    )}

                    {msg.requiresVerification && (
                      <div className="pt-4 border-l-2 border-primary/20 pl-4 italic text-sm text-foreground/80">
                        <p className="mb-2 font-serif" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                          {t.concierge.verificationNote}
                        </p>
                      </div>
                    )}

                    {msg.requiresSignIn && (
                      <div className="pt-2">
                        <Link
                          href="/account"
                          className="inline-flex items-center gap-2 text-[11px] tracking-[0.25em] uppercase text-primary hover:text-primary/80 border border-primary/40 hover:border-primary px-4 py-2 transition-colors"
                        >
                          {t.concierge.signInCta} →
                        </Link>
                      </div>
                    )}

                    {msg.escalated && (
                      <div className="mt-4 flex flex-col items-center">
                        <div className="w-24 h-px bg-primary/30 mb-4" />
                        <p className="font-serif italic text-primary/80 text-center text-sm" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                          {t.concierge.escalatedNote}
                        </p>
                        <div className="w-24 h-px bg-primary/30 mt-4" />
                      </div>
                    )}

                    {msg.debug && (
                      <div data-debug-id={msg.id}>
                        <ChatDebugPanel
                          debug={msg.debug}
                          expanded={expandedDebug.has(msg.id)}
                          onToggle={() => toggleDebugPanel(msg.id)}
                          size="md"
                        />
                      </div>
                    )}
                  </div>
                )}
              </div>
            </div>
          ))}
          
          {isTyping && (
            <div className="flex justify-start">
              <div className="max-w-2xl w-full">
                <div className="text-[11px] tracking-[0.3em] uppercase text-primary/80 font-medium mb-2">CLOCKWISE</div>
                <div className="border-l-2 border-primary/40 pl-5">
                  <span className="animate-pulse text-primary text-2xl">—</span>
                </div>
              </div>
            </div>
          )}

          {displayedPrompts.length > 0 && (
            <div className="flex flex-wrap gap-3">
              {displayedPrompts.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  onClick={() => sendSuggestedPrompt(prompt)}
                  className="text-left text-xs leading-snug text-foreground/70 hover:text-primary border border-white/10 hover:border-primary/30 px-4 py-2 transition-colors"
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}

          <DebugPrompts prompts={debugPrompts} onSend={handleSend} size="lg" />

          <div ref={messagesEndRef} />
        </div>
        </div>

        <div className="pt-3 border-t border-white/5 shrink-0">
          <form
            onSubmit={(e) => { e.preventDefault(); submitInput(); }}
            className="flex flex-col gap-2"
          >
            <div className="flex justify-between items-center gap-4 relative">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={outOfMessages ? t.concierge.quotaReached : t.concierge.inputPlaceholder}
                maxLength={maxMessageChars}
                className="w-full bg-transparent border-b border-white/20 h-11 text-sm font-light px-0 outline-none focus:border-primary/50 transition-colors"
                disabled={isTyping || outOfMessages}
              />
              <button
                type="submit"
                disabled={!input.trim() || isTyping || outOfMessages}
                className="text-[11px] tracking-[0.25em] uppercase text-primary/80 hover:text-primary disabled:opacity-50 transition-colors shrink-0"
              >
                {t.concierge.send}
              </button>
            </div>
            <ChatQuotaLine
              messagesLeft={messagesLeft}
              messageLimit={messageLimit}
              unlimited={unlimited}
              outOfMessages={outOfMessages}
              inputLength={input.length}
              maxMessageChars={maxMessageChars}
            />
            <p className="text-left text-[12px] leading-snug">
              <span className="text-foreground/70 font-medium tracking-widest uppercase">{t.concierge.encryptionActive}</span>
              <span className="text-foreground/40"> — </span>
              <span className="text-foreground/50">{t.concierge.aiDisclosure}</span>
            </p>
          </form>
        </div>
      </div>
    </motion.div>
  );
}
