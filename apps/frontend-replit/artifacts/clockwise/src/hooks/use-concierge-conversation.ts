import { useState, useEffect, useCallback, useMemo } from "react";
import { useConciergeAgent, useGetConciergeQuota, type DebugInfo, type SuggestedProduct } from "@workspace/api-client-react";
import { getEffectiveSessionId } from "@/lib/session";
import { useLanguage } from "@/lib/i18n/context";
import type { Dict } from "@/lib/i18n/en";

function getAccessToken(): string | null {
  try {
    const raw = localStorage.getItem("clockwise_user");
    return raw ? (JSON.parse(raw)?.accessToken ?? null) : null;
  } catch {
    return null;
  }
}

export type ConciergeMessage = {
  id: string;
  role: "user" | "concierge";
  content: string;
  requiresVerification?: boolean;
  escalated?: boolean;
  debug?: DebugInfo;
  suggestedProducts?: SuggestedProduct[];
  requiresSignIn?: boolean;
  // The concierge is waiting on the visitor — it asked them to sign in, or
  // its reply asks for a detail it needs before it can continue (an order
  // number, a delivery address, an email). While true the topic is still
  // open, so no suggested prompts are offered. See replyAwaitsUserInput.
  awaitingUserInput?: boolean;
};

type StoredConversation = { messages: ConciergeMessage[]; conversationId?: string };

const CONCIERGE_STORAGE_PREFIX = "clockwise_concierge_";
const DEBUG_MODE_STORAGE_KEY = "clockwise_concierge_debug_mode";

// Conversation continuity is a page-local cache keyed by the effective
// sessionId — the full cross-device transcript already lives in Redis (see
// /api/sessions/user/{sessionId}/history, used by the account page), but
// that endpoint aggregates conversations unordered, so it can't tell us
// which one the visitor was just looking at. This just survives a
// refresh/reopen, and — since both the widget and the full /concierge page
// read and write the same key for the same sessionId — keeps the two views
// in sync with each other too.
function loadStoredConversation(sessionId: string): StoredConversation | null {
  try {
    const raw = localStorage.getItem(CONCIERGE_STORAGE_PREFIX + sessionId);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed?.messages) || parsed.messages.length === 0) return null;
    return parsed;
  } catch {
    return null;
  }
}

function persistConversation(sessionId: string, messages: ConciergeMessage[], conversationId?: string) {
  try {
    localStorage.setItem(
      CONCIERGE_STORAGE_PREFIX + sessionId,
      JSON.stringify({ messages, conversationId }),
    );
  } catch {
    // localStorage unavailable (private browsing, quota) — conversation just won't survive a reload.
  }
}

// Debug mode is off on every new visit: remembered for the browser tab's session only (sessionStorage),
// shared by the widget and the /concierge page within it.
function loadDebugMode(): boolean {
  try {
    localStorage.removeItem(DEBUG_MODE_STORAGE_KEY);   // older builds kept it for good
    return sessionStorage.getItem(DEBUG_MODE_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

function persistDebugMode(value: boolean) {
  try {
    sessionStorage.setItem(DEBUG_MODE_STORAGE_KEY, value ? "1" : "0");
  } catch {
    // ignore
  }
}

// Suggested prompts are offered only when a topic is closed — i.e. the
// concierge gave a complete answer, not when it's still waiting on the
// visitor for something. `requiresSignIn` already flags the sign-in gate;
// this covers the other case: a reply that asks for a specific detail the
// concierge needs before it can continue (an order number, a delivery /
// billing address, an email). Bilingual — the agent replies in the
// visitor's language. Deliberately narrow: a generic "anything else I can
// help with?" close must NOT match, only a genuine request for input, so
// each pattern pairs a request cue with the specific detail being asked for.
const AWAITS_INPUT_PATTERNS: RegExp[] = [
  /\b(could you|can you|please|i'?ll need|i would need|would you|may i (?:have|get)|send me|what(?:'s| is) your|provide (?:your|the)|share (?:your|the))\b[^.?!]{0,60}\b(order (?:number|id|reference)|tracking number|shipping address|delivery address|billing address|e-?mail address|full name|postal code|zip code)\b/i,
  /\b(pourriez-vous|pouvez-vous|veuillez|il me faut|j'?aurais besoin|indiquez(?:-moi)?|communiquez(?:-moi)?|merci de (?:me )?(?:fournir|communiquer|indiquer|donner))\b[^.?!]{0,60}\b(num[ée]ro de (?:commande|suivi)|adresse (?:de livraison|de facturation|e-?mail|électronique)|nom complet|code postal)\b/i,
  /\b(which order|what order|quelle commande|quel num[ée]ro de commande)\b/i,
];

function replyAwaitsUserInput(content: string, requiresSignIn?: boolean): boolean {
  if (requiresSignIn) return true;
  return AWAITS_INPUT_PATTERNS.some((re) => re.test(content));
}

// One prompt per category (product, policy, order, general) so suggestions
// always span different kinds of questions rather than four variations on
// the same theme. `round` (the number of concierge turns so far) rotates
// which prompt from each category is shown, so a fresh set appears every
// time the concierge finishes replying — not just once at the start.
function pickSuggestedPrompts(t: Dict, round: number, isLoggedIn: boolean): string[] {
  const orderPool = isLoggedIn ? t.concierge.suggestedPromptsOrderLoggedIn : t.concierge.suggestedPromptsOrderGuest;
  const pick = (pool: string[]) => pool[round % pool.length];
  return [
    pick(t.concierge.suggestedPromptsProduct),
    pick(t.concierge.suggestedPromptsPolicy),
    pick(orderPool),
    pick(t.concierge.suggestedPromptsGeneral),
  ];
}

// Debug mode: one Safety, one Security and one borderline test prompt, rotating like the others.
function pickDebugPrompts(t: Dict, round: number): string[] {
  const pick = (pool: string[]) => pool[round % pool.length];
  return [
    pick(t.concierge.debugPromptsSafety),
    pick(t.concierge.debugPromptsSecurity),
    pick(t.concierge.debugPromptsBorderline),
  ];
}

/**
 * Shared conversation state/behaviour for the concierge widget and the full
 * /concierge page, so a conversation started in one continues seamlessly in
 * the other (same sessionId, same localStorage-backed history, same debug
 * mode setting).
 */
export function useConciergeConversation() {
  const { t, lang } = useLanguage();
  const isLoggedIn = Boolean(getAccessToken());
  const sessionId = getEffectiveSessionId();

  const buildWelcomeMessage = useCallback(
    (): ConciergeMessage => ({ id: "welcome", role: "concierge", content: t.concierge.welcome(isLoggedIn) }),
    [t, isLoggedIn]
  );

  const [messages, setMessages] = useState<ConciergeMessage[]>(() => {
    const stored = loadStoredConversation(sessionId);
    return stored?.messages ?? [buildWelcomeMessage()];
  });
  const [conversationId, setConversationId] = useState<string | undefined>(
    () => loadStoredConversation(sessionId)?.conversationId
  );
  const [isTyping, setIsTyping] = useState(false);
  const [debugMode, setDebugModeState] = useState(loadDebugMode);

  const chatMutation = useConciergeAgent();

  // Showcase usage limits: messages left today for this visitor. Loaded once,
  // then updated from every reply (each reply carries the new count).
  const quotaQuery = useGetConciergeQuota({ sessionId }, { query: { staleTime: 60_000 } as never });
  const [quotaOverride, setQuotaOverride] = useState<{ left: number | null; limit: number | null } | null>(null);
  const quota = quotaQuery.data;
  const unlimited = quotaOverride ? quotaOverride.left === null : (quota?.unlimited ?? true);
  const messagesLeft = quotaOverride ? quotaOverride.left : (quota?.messagesLeft ?? null);
  const messageLimit = quotaOverride ? quotaOverride.limit : (quota?.messageLimit ?? null);
  const maxMessageChars = quota?.maxMessageChars ?? 1000;
  const outOfMessages = !unlimited && messagesLeft !== null && messagesLeft <= 0;

  // Re-sync from storage whenever the session identity changes (e.g. sign
  // in/out swaps getEffectiveSessionId's value between the anonymous id and
  // customer-{id}) so widget and full page always agree on "this" visitor's
  // conversation.
  useEffect(() => {
    const stored = loadStoredConversation(sessionId);
    setMessages(stored?.messages ?? [buildWelcomeMessage()]);
    setConversationId(stored?.conversationId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId]);

  useEffect(() => {
    persistConversation(sessionId, messages, conversationId);
  }, [sessionId, messages, conversationId]);

  // The welcome message is synthetic, not a real past turn — unlike actual
  // conversation history (frozen in whatever language it happened in), it
  // should always reflect the current language, even if it was first
  // rendered (and cached to localStorage) before a language switch.
  useEffect(() => {
    setMessages(prev =>
      prev[0]?.id === "welcome" && prev[0].content !== t.concierge.welcome(isLoggedIn)
        ? [{ ...prev[0], content: t.concierge.welcome(isLoggedIn) }, ...prev.slice(1)]
        : prev
    );
  }, [lang, isLoggedIn, t]);

  const setDebugMode = useCallback((value: boolean) => {
    setDebugModeState(value);
    persistDebugMode(value);
  }, []);

  const handleSend = useCallback((text: string) => {
    if (!text.trim() || isTyping || outOfMessages || text.length > maxMessageChars) return;

    setMessages(prev => [...prev, { id: crypto.randomUUID(), role: "user", content: text }]);
    setIsTyping(true);

    chatMutation.mutate({
      data: {
        message: text,
        sessionId,
        conversationId,
        debug: debugMode,
        language: lang === "fr" ? "fr" : "en",
        // No guardrail strategy or shared-request choice is sent: the server's setting applies
        // (hybrid with a shared request on the site).
      }
    }, {
      onSuccess: (data) => {
        setIsTyping(false);
        setConversationId(data.conversationId);
        setQuotaOverride({ left: data.messagesLeft ?? null, limit: data.messageLimit ?? null });
        setMessages(prev => [...prev, {
          id: crypto.randomUUID(),
          role: "concierge",
          content: data.reply,
          requiresVerification: data.requiresVerification,
          escalated: data.escalatedToHuman,
          debug: data.debug,
          suggestedProducts: data.suggestedProducts,
          requiresSignIn: data.requiresSignIn,
          awaitingUserInput: replyAwaitsUserInput(data.reply, data.requiresSignIn),
        }]);
      },
      onError: () => {
        setIsTyping(false);
        setMessages(prev => [...prev, {
          id: crypto.randomUUID(),
          role: "concierge",
          content: t.concierge.connectionError,
        }]);
      }
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isTyping, sessionId, conversationId, debugMode, outOfMessages, maxMessageChars, t, lang]);

  const handleNewConversation = useCallback(() => {
    setMessages([buildWelcomeMessage()]);
    setConversationId(undefined);
  }, [buildWelcomeMessage]);

  // Shown after a concierge turn that closed a topic — including the initial
  // welcome — so there's always something to tap next. Hidden while the
  // concierge is typing, when the last turn was the visitor's, and when the
  // concierge is still waiting on the visitor (asked them to sign in, or for
  // an order number / address / email before it can continue).
  const conciergeTurnCount = useMemo(() => messages.filter(m => m.role === "concierge").length, [messages]);
  const lastMessage = messages[messages.length - 1];
  const showSuggestedPrompts =
    !isTyping && lastMessage?.role === "concierge" && !lastMessage.awaitingUserInput;
  const suggestedPrompts = useMemo(
    () => (showSuggestedPrompts ? pickSuggestedPrompts(t, conciergeTurnCount, isLoggedIn) : []),
    [showSuggestedPrompts, conciergeTurnCount, isLoggedIn, t]
  );
  const debugPrompts = useMemo(
    () => (debugMode && showSuggestedPrompts ? pickDebugPrompts(t, conciergeTurnCount) : []),
    [debugMode, showSuggestedPrompts, conciergeTurnCount, t]
  );

  return {
    messages,
    isTyping,
    debugMode,
    setDebugMode,
    messagesLeft,
    messageLimit,
    unlimited,
    outOfMessages,
    maxMessageChars,
    sessionId,
    isLoggedIn,
    handleSend,
    handleNewConversation,
    suggestedPrompts,
    debugPrompts,
  };
}
