import { useState, useEffect, useCallback, useRef } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { getEffectiveSessionId } from "@/lib/session";
import { useLanguage } from "@/lib/i18n/context";
import type { Dict } from "@/lib/i18n/en";
import { Link } from "wouter";
import { LogOut, Package, MessageSquare, Shield, User, Sparkles, Copy, Check } from "lucide-react";

// ── Types ─────────────────────────────────────────────────────────────────────

type Address = { line1: string; city: string; postcode: string; country: string };

type UserProfile = {
  isLoggedIn: boolean;
  customerId: number;
  firstName: string;
  lastName: string;
  email: string;
  phone: string;
  loyaltyTier: string;
  preferredLanguage: string;
  address: Address;
  accessToken?: string;
};

type OrderSummary = {
  order_number: string;
  order_date: string;
  order_status: string;
  shipping_status: string;
  product_id: string;
  product_name: string;
  brand: string;
  model: string;
  quantity: number;
  total_amount_eur: number;
  shipping_city: string;
  shipping_country: string;
  shipping_postal_code: string;
  estimated_delivery_date?: string;
  tracking_number?: string;
  shipping_carrier?: string;
};

type Turn = { role: string; content: string };
type Conversation = { conversation_id: string; turns: Turn[] };
type UserHistory = { session_id: string; conversations: Conversation[]; total_turns: number };

// ── localStorage helpers ──────────────────────────────────────────────────────

const PROFILE_KEY = "clockwise_user";

function loadProfile(): UserProfile | null {
  try {
    const raw = localStorage.getItem(PROFILE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function persistProfile(p: UserProfile) {
  localStorage.setItem(PROFILE_KEY, JSON.stringify(p));
}

// Reads the JWT's own exp claim so the UI can log out proactively when it
// elapses, rather than only reacting after some API call happens to notice
// a 401 — a customer idling on a tab that makes no requests would otherwise
// stay "logged in" on screen indefinitely past actual expiry. This is a
// plain base64 decode for UX timing only; the token is never trusted
// client-side, every request is still verified server-side.
function getTokenExpiryMs(token: string): number | null {
  try {
    const payload = token.split(".")[1];
    const json = JSON.parse(atob(payload.replace(/-/g, "+").replace(/_/g, "/")));
    return typeof json.exp === "number" ? json.exp * 1000 : null;
  } catch {
    return null;
  }
}

function apiToProfile(data: Record<string, any>, accessToken?: string): UserProfile {
  // Handles both { access_token, profile: {...} } (login/register) and flat CustomerProfile
  const p = data.profile ?? data;
  return {
    isLoggedIn: true,
    customerId: p.customer_id,
    firstName: p.first_name ?? "",
    lastName: p.last_name ?? "",
    email: p.email ?? "",
    phone: p.phone_number ?? "",
    loyaltyTier: p.loyalty_tier ?? "standard",
    preferredLanguage: p.preferred_language ?? "fr",
    address: {
      line1: p.address_line_1 ?? "",
      city: p.city ?? "",
      postcode: p.postal_code ?? "",
      country: p.country ?? "",
    },
    accessToken: accessToken ?? data.access_token ?? undefined,
  };
}

// ── Sub-components ────────────────────────────────────────────────────────────

function FieldRow({ label, id, children }: { label: string; id: string; children: React.ReactNode }) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id} className="text-xs uppercase tracking-[0.15em] text-muted-foreground">{label}</Label>
      {children}
    </div>
  );
}

function inputCls(extra = "") {
  return `rounded-none bg-background border-white/20 h-12 text-base focus:border-primary/50 ${extra}`;
}

// ── Auth forms ────────────────────────────────────────────────────────────────

function AuthView({ onLogin, sessionExpired, autoDemo = false }: { onLogin: (p: UserProfile) => void; sessionExpired?: boolean; autoDemo?: boolean }) {
  const { t } = useLanguage();
  const [loginEmail, setLoginEmail] = useState("");
  const [loginPw, setLoginPw] = useState("");
  const [loginError, setLoginError] = useState("");
  const [loginLoading, setLoginLoading] = useState(false);

  const [regFirst, setRegFirst] = useState("");
  const [regLast, setRegLast] = useState("");
  const [regEmail, setRegEmail] = useState("");
  const [regPw, setRegPw] = useState("");
  const [regError, setRegError] = useState("");
  const [regLoading, setRegLoading] = useState(false);
  const [regDone, setRegDone] = useState(false);

  const [demoError, setDemoError] = useState("");
  const [demoLoading, setDemoLoading] = useState(false);
  const autoDemoFired = useRef(false);

  async function handleDemoLogin() {
    setDemoError(""); setDemoLoading(true);
    try {
      const res = await fetch("/api/auth/demo-login", {
        method: "POST",
        headers: { "X-Demo-Api-Key": import.meta.env.VITE_DEMO_API_KEY ?? "" },
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setDemoError(err.detail ?? t.account.demoUnavailable);
        return;
      }
      const data = await res.json();
      const p = apiToProfile(data);
      persistProfile(p);
      onLogin(p);
    } catch {
      setDemoError(t.account.authServiceUnreachable);
    } finally {
      setDemoLoading(false);
    }
  }

  // A "Try the Demo" link from the showcase lands here with ?demo=1 — sign the
  // visitor straight in as a sample client instead of making them find the
  // button. Fires once; if it fails, the banner button and forms are still here.
  useEffect(() => {
    if (!autoDemo || autoDemoFired.current || !import.meta.env.VITE_DEMO_API_KEY) return;
    autoDemoFired.current = true;
    void handleDemoLogin();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoDemo]);

  async function handleLogin(e: React.FormEvent) {
    e.preventDefault();
    setLoginError(""); setLoginLoading(true);
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: loginEmail, password: loginPw }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setLoginError(err.detail ?? t.account.invalidCredentials);
        return;
      }
      const data = await res.json();
      const p = apiToProfile(data);
      persistProfile(p);
      onLogin(p);
    } catch {
      setLoginError(t.account.authServiceUnreachable);
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleRegister(e: React.FormEvent) {
    e.preventDefault();
    setRegError(""); setRegLoading(true);
    if (!regFirst || !regLast || !regEmail || !regPw) {
      setRegError(t.account.allFieldsRequired); setRegLoading(false); return;
    }
    try {
      const res = await fetch("/api/auth/register", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ first_name: regFirst, last_name: regLast, email: regEmail, password: regPw }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setRegError(err.detail ?? t.account.registrationFailed);
        return;
      }
      const data = await res.json();
      // register now returns { access_token, profile } same as login
      const p = apiToProfile(data);
      persistProfile(p);
      setRegDone(true);
      setTimeout(() => onLogin(p), 800);
    } catch {
      setRegError(t.account.registrationServiceUnreachable);
    } finally {
      setRegLoading(false);
    }
  }

  // While the showcase's auto sign-in is in flight, hold a quiet placeholder
  // rather than flashing the full login/register form for a moment.
  if (autoDemo && import.meta.env.VITE_DEMO_API_KEY && !demoError) {
    return (
      <div className="container mx-auto px-4 py-32 max-w-lg text-center">
        <Sparkles className="w-5 h-5 text-primary mx-auto mb-6 animate-pulse" />
        <h1 className="font-serif text-3xl md:text-4xl mb-4">{t.account.clientPortal}</h1>
        <p className="text-muted-foreground font-light text-lg">{t.account.demoAutoSigningIn}</p>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-24 max-w-5xl">
      <div className="text-center mb-16">
        <h1 className="font-serif text-4xl md:text-5xl mb-4">{t.account.clientPortal}</h1>
        <p className="text-muted-foreground font-light text-lg">
          {t.account.clientPortalSubtitle}
        </p>
      </div>

      {sessionExpired && (
        <div className="max-w-2xl mx-auto mb-10 border border-amber-400/30 bg-amber-400/5 px-6 py-4 text-center">
          <p className="text-sm text-amber-400">{t.account.sessionExpired}</p>
        </div>
      )}

      {import.meta.env.VITE_DEMO_API_KEY && (
        <div className="max-w-2xl mx-auto mb-16 border border-primary/30 bg-primary/5 px-6 py-5 flex items-center justify-between gap-6 flex-wrap">
          <div className="flex items-start gap-3">
            <Sparkles className="w-4 h-4 text-primary mt-0.5 shrink-0" />
            <div>
              <p className="text-xs tracking-widest uppercase text-primary mb-1">{t.account.recruitersReviewers}</p>
              <p className="text-base text-muted-foreground font-light leading-relaxed">
                {t.account.recruitersBody}
              </p>
            </div>
          </div>
          <div className="shrink-0">
            <Button
              type="button"
              variant="outline"
              onClick={handleDemoLogin}
              disabled={demoLoading}
              className="rounded-none h-11 px-6 tracking-widest uppercase text-xs border-primary text-primary hover:bg-primary/10"
            >
              {demoLoading ? t.account.signingIn : t.account.tryDemo}
            </Button>
          </div>
          {demoError && <p className="text-xs text-destructive w-full">{demoError}</p>}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-16 lg:gap-24">
        {/* Login */}
        <div>
          <h2 className="font-serif text-3xl mb-8 border-b border-white/10 pb-4">{t.account.existingClient}</h2>
          <form className="space-y-6" onSubmit={handleLogin}>
            <FieldRow label={t.account.emailAddress} id="login-email">
              <Input id="login-email" type="email" value={loginEmail} onChange={e => setLoginEmail(e.target.value)} className={inputCls()} />
            </FieldRow>
            <FieldRow label={t.account.password} id="login-pw">
              <Input id="login-pw" type="password" value={loginPw} onChange={e => setLoginPw(e.target.value)} className={inputCls()} />
            </FieldRow>
            {loginError && <p className="text-xs text-destructive">{loginError}</p>}
            <Button type="submit" disabled={loginLoading} className="w-full rounded-none h-12 tracking-widest uppercase text-sm bg-primary text-primary-foreground hover:bg-primary/90">
              {loginLoading ? t.account.signingIn : t.account.signIn}
            </Button>
            <div className="text-center">
              <button type="button" className="text-xs text-muted-foreground hover:text-foreground underline underline-offset-4">
                {t.account.forgotPassword}
              </button>
            </div>
          </form>
        </div>

        {/* Register */}
        <div>
          <h2 className="font-serif text-3xl mb-8 border-b border-white/10 pb-4">{t.account.newApplication}</h2>
          <p className="text-base text-muted-foreground font-light leading-relaxed mb-6">
            {t.account.newApplicationBody}
          </p>
          {regDone ? (
            <p className="text-sm text-primary font-light italic">{t.account.accountCreated}</p>
          ) : (
            <form className="space-y-5" onSubmit={handleRegister}>
              <div className="grid grid-cols-2 gap-4">
                <FieldRow label={t.account.firstName} id="reg-first">
                  <Input id="reg-first" value={regFirst} onChange={e => setRegFirst(e.target.value)} className={inputCls()} />
                </FieldRow>
                <FieldRow label={t.account.lastName} id="reg-last">
                  <Input id="reg-last" value={regLast} onChange={e => setRegLast(e.target.value)} className={inputCls()} />
                </FieldRow>
              </div>
              <FieldRow label={t.account.emailAddress} id="reg-email">
                <Input id="reg-email" type="email" value={regEmail} onChange={e => setRegEmail(e.target.value)} className={inputCls()} />
              </FieldRow>
              <FieldRow label={t.account.password} id="reg-pw">
                <Input id="reg-pw" type="password" value={regPw} onChange={e => setRegPw(e.target.value)} className={inputCls()} />
              </FieldRow>
              {regError && <p className="text-xs text-destructive">{regError}</p>}
              <Button type="submit" disabled={regLoading} variant="outline" className="w-full rounded-none h-12 tracking-widest uppercase text-sm border-primary text-primary hover:bg-primary/10">
                {regLoading ? t.account.creatingAccount : t.account.applyForAccount}
              </Button>
            </form>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Dashboard tabs ────────────────────────────────────────────────────────────

function ProfileTab({ profile }: { profile: UserProfile }) {
  const { t } = useLanguage();

  return (
    <div className="space-y-8 max-w-xl">
      <p className="text-xs text-muted-foreground/70 font-light leading-relaxed border-l-2 border-white/10 pl-4">
        {t.account.demoFieldsDisabled}
      </p>

      <div>
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-5">{t.account.personalInformation}</h3>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-4">
            <FieldRow label={t.account.firstName} id="p-first">
              <Input id="p-first" value={profile.firstName} disabled className={inputCls()} />
            </FieldRow>
            <FieldRow label={t.account.lastName} id="p-last">
              <Input id="p-last" value={profile.lastName} disabled className={inputCls()} />
            </FieldRow>
          </div>
          <FieldRow label={t.account.emailAddress} id="p-email">
            <Input id="p-email" type="email" value={profile.email} disabled className={inputCls()} />
          </FieldRow>
          <FieldRow label={t.account.phone} id="p-phone">
            <Input id="p-phone" type="tel" value={profile.phone} disabled className={inputCls()} />
          </FieldRow>
        </div>
      </div>

      <div>
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-5">{t.account.deliveryAddress}</h3>
        <div className="space-y-4">
          <FieldRow label={t.account.address} id="p-line1">
            <Input id="p-line1" value={profile.address.line1} disabled className={inputCls()} />
          </FieldRow>
          <div className="grid grid-cols-2 gap-4">
            <FieldRow label={t.account.city} id="p-city">
              <Input id="p-city" value={profile.address.city} disabled className={inputCls()} />
            </FieldRow>
            <FieldRow label={t.account.postcode} id="p-postcode">
              <Input id="p-postcode" value={profile.address.postcode} disabled className={inputCls()} />
            </FieldRow>
          </div>
          <FieldRow label={t.account.country} id="p-country">
            <Input id="p-country" value={profile.address.country} disabled className={inputCls()} />
          </FieldRow>
        </div>
      </div>
    </div>
  );
}

const ORDER_STATUS_STYLE: Record<string, string> = {
  delivered:  "text-emerald-400 border-emerald-400/30 bg-emerald-400/5",
  shipped:    "text-primary border-primary/30 bg-primary/5",
  processing: "text-amber-400 border-amber-400/30 bg-amber-400/5",
  confirmed:  "text-amber-400 border-amber-400/30 bg-amber-400/5",
  cancelled:  "text-destructive border-destructive/30 bg-destructive/5",
  refunded:   "text-destructive border-destructive/30 bg-destructive/5",
  pending:    "text-muted-foreground border-white/20 bg-white/5",
};

function fmtDate(iso: string, t: Dict) {
  const d = new Date(iso);
  return isNaN(d.getTime()) ? iso : d.toLocaleDateString(t.account.dateLocale, { day: "numeric", month: "long", year: "numeric" });
}

function fmtEur(amount: number, t: Dict) {
  return new Intl.NumberFormat(t.account.currencyLocale, { style: "currency", currency: "EUR" }).format(amount);
}

function OrderCard({ o }: { o: OrderSummary }) {
  const { t } = useLanguage();
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);

  const copyOrderNumber = (e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard
      ?.writeText(o.order_number)
      .then(() => {
        setCopied(true);
        setTimeout(() => setCopied(false), 2000);
      })
      .catch(() => {});
  };
  const statusStyle = ORDER_STATUS_STYLE[o.order_status] ?? "text-muted-foreground border-white/20 bg-white/5";
  const shippingLabel = t.account.shippingStatusLabel(o.shipping_status);

  return (
    <div className="border border-white/10">
      {/* A native <button> gets user-select: none from the browser's default
          stylesheet, which would make the order number unselectable — use a
          div with button semantics instead so text inside stays selectable. */}
      <div
        role="button"
        tabIndex={0}
        onClick={() => setExpanded(x => !x)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            setExpanded(x => !x);
          }
        }}
        className="w-full text-left p-5 hover:bg-white/3 transition-colors cursor-pointer"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 min-w-0">
            <Link
              href={`/collection/${o.product_id}`}
              onClick={(e) => e.stopPropagation()}
              className="font-serif text-lg leading-tight hover:text-primary transition-colors underline-offset-4 hover:underline inline-block"
            >
              {o.product_name}
            </Link>
            <div onClick={(e) => e.stopPropagation()} className="flex items-center gap-2 mt-1">
              <span className="text-xs tracking-[0.15em] uppercase text-muted-foreground select-text cursor-text">
                {o.order_number}
              </span>
              <button
                type="button"
                onClick={copyOrderNumber}
                aria-label={copied ? t.account.orderNumberCopied : t.account.copyOrderNumber}
                title={copied ? t.account.orderNumberCopied : t.account.copyOrderNumber}
                className="text-muted-foreground/50 hover:text-foreground transition-colors shrink-0"
              >
                {copied ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>
          <div className="flex items-center gap-3 shrink-0">
            <span className={`text-[12px] tracking-widest uppercase border px-2 py-0.5 ${statusStyle}`}>
              {t.account.orderStatusLabel(o.order_status)}
            </span>
            <span className="text-primary text-xs">{expanded ? "−" : "+"}</span>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4 pt-4 border-t border-white/10 text-left">
          <div>
            <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.orderDate}</p>
            <p className="text-sm font-light">{fmtDate(o.order_date, t)}</p>
          </div>
          <div>
            <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">
              {o.estimated_delivery_date ? t.account.estDelivery : t.account.shipping}
            </p>
            <p className="text-sm font-light">
              {o.estimated_delivery_date ? fmtDate(o.estimated_delivery_date, t) : shippingLabel}
            </p>
          </div>
          <div>
            <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.shipTo}</p>
            <p className="text-sm font-light">{o.shipping_city}, {o.shipping_country}</p>
          </div>
        </div>
      </div>

      {expanded && (
        <div className="border-t border-white/10 px-5 py-4 space-y-4 bg-white/2">
          <div className="grid grid-cols-2 gap-x-8 gap-y-3 text-sm">
            <div>
              <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.quantity}</p>
              <p className="font-light">{o.quantity} × {fmtEur(o.total_amount_eur / o.quantity, t)}</p>
            </div>
            <div>
              <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.total}</p>
              <p className="font-light">{fmtEur(o.total_amount_eur, t)}</p>
            </div>
            <div>
              <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.shippingAddress}</p>
              <p className="font-light">{o.shipping_city}, {o.shipping_postal_code}, {o.shipping_country}</p>
            </div>
            <div>
              <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.shippingStatus}</p>
              <p className="font-light">{shippingLabel}</p>
            </div>
            {o.shipping_carrier && (
              <div>
                <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.carrier}</p>
                <p className="font-light">{o.shipping_carrier}</p>
              </div>
            )}
            {o.tracking_number && (
              <div>
                <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">{t.account.tracking}</p>
                <p className="font-mono text-xs text-muted-foreground/70">{o.tracking_number}</p>
              </div>
            )}
          </div>
          <div className="pt-2">
            <Link href={`/concierge?order=${encodeURIComponent(o.order_number)}`}>
              <Button variant="outline" size="sm" className="rounded-none h-8 px-4 tracking-widest uppercase text-[11px] border-white/20 hover:border-primary/50">
                {t.account.askConciergeAboutOrder}
              </Button>
            </Link>
          </div>
        </div>
      )}
    </div>
  );
}

function OrdersTab({ profile, onSessionExpired }: { profile: UserProfile; onSessionExpired: () => void }) {
  const { t } = useLanguage();
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function load() {
      try {
        const res = await fetch("/api/orders/my", {
          headers: profile.accessToken ? { Authorization: `Bearer ${profile.accessToken}` } : {},
        });
        if (!res.ok) {
          // A 401 here means the token expired between page load and this
          // request — log out for real (see Account's handleSessionExpired)
          // rather than leaving a dead-end message in just this tab while
          // the rest of the page still acts signed in.
          if (res.status === 401) { onSessionExpired(); return; }
          setError(t.account.unableToLoadOrders);
          return;
        }
        setOrders(await res.json());
      } catch {
        setError(t.account.unableToReachOrderService);
      } finally {
        setLoading(false);
      }
    }
    load();
  }, [profile.accessToken, onSessionExpired]);

  if (loading) return <p className="text-sm text-muted-foreground animate-pulse">{t.account.loadingOrders}</p>;

  if (error) return (
    <div className="space-y-4">
      <p className="text-sm text-destructive">{error}</p>
      <Link href="/concierge">
        <Button variant="outline" className="rounded-none h-10 px-6 tracking-widest uppercase text-xs border-white/20 hover:border-primary/50">
          {t.account.contactConcierge}
        </Button>
      </Link>
    </div>
  );

  if (orders.length === 0) return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground font-light">{t.account.noOrders}</p>
      <Link href="/collection">
        <Button variant="outline" className="rounded-none h-10 px-6 tracking-widest uppercase text-xs border-white/20 hover:border-primary/50">
          {t.account.browseCollection}
        </Button>
      </Link>
    </div>
  );

  return (
    <div className="max-w-2xl space-y-3">
      <p className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-6">
        {t.account.ordersCount(orders.length)}
      </p>
      {orders.map(o => <OrderCard key={o.order_number} o={o} />)}
      <div className="pt-4 border-t border-white/10">
        <p className="text-xs text-muted-foreground mb-3">{t.account.needHelp}</p>
        <Link href="/concierge">
          <Button variant="outline" className="rounded-none h-10 px-6 tracking-widest uppercase text-xs border-white/20 hover:border-primary/50">
            {t.account.contactConcierge}
          </Button>
        </Link>
      </div>
    </div>
  );
}

function ConciergeHistoryTab({ profile, onSessionExpired }: { profile: UserProfile; onSessionExpired: () => void }) {
  const { t } = useLanguage();
  const sessionId = getEffectiveSessionId();
  const [history, setHistory] = useState<UserHistory | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);

  const fetchHistory = useCallback(async () => {
    setLoading(true); setError("");
    try {
      // The session-history endpoint requires proof of ownership for a
      // signed-in customer's session id (customer-{id}) — same bearer
      // token /orders/my already sends, see OrdersTab above.
      const res = await fetch(`/api/sessions/user/${sessionId}/history`, {
        headers: profile.accessToken ? { Authorization: `Bearer ${profile.accessToken}` } : {},
      });
      if (!res.ok) {
        if (res.status === 401) { onSessionExpired(); return; }
        setError(t.account.unableToLoadHistory);
        return;
      }
      setHistory(await res.json());
    } catch {
      setError(t.account.unableToReachSessionService);
    } finally {
      setLoading(false);
    }
  }, [sessionId, profile.accessToken, onSessionExpired]);

  useEffect(() => { fetchHistory(); }, [fetchHistory]);

  if (loading) return <p className="text-sm text-muted-foreground animate-pulse">{t.account.loadingConversations}</p>;
  if (error) return <p className="text-sm text-destructive">{error}</p>;

  const conversations = history?.conversations ?? [];

  if (conversations.length === 0) {
    return (
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground font-light">{t.account.noConversations}</p>
        <Link href="/concierge">
          <Button variant="outline" className="rounded-none h-10 px-6 tracking-widest uppercase text-xs border-white/20 hover:border-primary/50">
            {t.account.startConversation}
          </Button>
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-2xl">
      <p className="text-xs text-muted-foreground tracking-widest uppercase mb-6">
        {t.account.messagesAcross(history?.total_turns ?? 0, conversations.length)}
      </p>

      {conversations.map((conv, idx) => {
        const isOpen = expanded === conv.conversation_id;
        const preview = conv.turns.find(turn => turn.role === "user")?.content ?? "";
        return (
          <div key={conv.conversation_id} className="border border-white/10">
            <button
              type="button"
              onClick={() => setExpanded(isOpen ? null : conv.conversation_id)}
              className="w-full flex justify-between items-start p-4 text-left hover:bg-white/5 transition-colors"
            >
              <div className="flex-1 min-w-0 pr-4">
                <p className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-1">
                  {t.account.conversationLabel(idx + 1, conv.turns.length)}
                </p>
                <p className="text-sm text-foreground/70 truncate font-light italic" style={{ fontFamily: '"Cormorant Garamond", serif' }}>
                  "{preview.slice(0, 90)}{preview.length > 90 ? "…" : ""}"
                </p>
              </div>
              <span className="text-primary text-xs mt-1">{isOpen ? "−" : "+"}</span>
            </button>

            {isOpen && (
              <div className="border-t border-white/10 divide-y divide-white/5">
                {conv.turns.map((turn, ti) => (
                  <div key={ti} className={`px-4 py-3 ${turn.role === "user" ? "bg-white/3" : ""}`}>
                    <p className="text-[12px] tracking-widest uppercase text-muted-foreground mb-1">
                      {turn.role === "user" ? t.account.client : t.account.clockwise}
                    </p>
                    <p className={`text-sm leading-relaxed ${turn.role === "user" ? "text-foreground/70 italic" : "text-foreground/80"}`}
                       style={turn.role === "user" ? { fontFamily: '"Cormorant Garamond", serif' } : {}}>
                      {turn.content}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function SecurityTab() {
  const { t } = useLanguage();

  return (
    <div className="max-w-sm space-y-8">
      <div>
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-5">{t.account.changePassword}</h3>
        <p className="text-xs text-muted-foreground/70 font-light leading-relaxed border-l-2 border-white/10 pl-4 mb-5">
          {t.account.demoFieldsDisabled}
        </p>
        <div className="space-y-4">
          <FieldRow label={t.account.currentPassword} id="sec-current">
            <Input id="sec-current" type="password" value="••••••••" disabled className={inputCls()} />
          </FieldRow>
          <FieldRow label={t.account.newPassword} id="sec-next">
            <Input id="sec-next" type="password" disabled className={inputCls()} />
          </FieldRow>
          <FieldRow label={t.account.confirmNewPassword} id="sec-confirm">
            <Input id="sec-confirm" type="password" disabled className={inputCls()} />
          </FieldRow>
        </div>
      </div>

      <div className="border-t border-white/10 pt-6 space-y-3">
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground">{t.account.session}</h3>
        <p className="text-xs text-muted-foreground font-light leading-relaxed">
          {t.account.sessionBody}
        </p>
        <p className="text-[11px] font-mono text-muted-foreground/60 break-all">{getEffectiveSessionId()}</p>
      </div>
    </div>
  );
}

function AboutAccountTab() {
  const { t } = useLanguage();
  return (
    <div className="max-w-2xl space-y-8">
      <div className="flex items-start gap-3 border border-primary/30 bg-primary/5 px-6 py-5">
        <Sparkles className="w-4 h-4 text-primary mt-0.5 shrink-0" />
        <div>
          <h3 className="text-xs tracking-widest uppercase text-primary mb-2">{t.account.aboutAccountTitle}</h3>
          <p className="text-sm text-muted-foreground font-light leading-relaxed">
            {t.account.aboutAccountIntro}
          </p>
        </div>
      </div>

      <div className="space-y-3">
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground">{t.account.aboutAccountDataTitle}</h3>
        <p className="text-sm text-muted-foreground font-light leading-relaxed">
          {t.account.aboutAccountDataBody}
        </p>
      </div>

      <div className="space-y-3 border-t border-white/10 pt-6">
        <h3 className="text-xs tracking-[0.15em] uppercase text-muted-foreground">{t.account.aboutAccountScopeTitle}</h3>
        <p className="text-sm text-muted-foreground font-light leading-relaxed">
          {t.account.aboutAccountScopeBody}
        </p>
      </div>

      <Link
        href="/showcase"
        className="inline-flex items-center gap-1.5 text-xs tracking-[0.15em] uppercase text-primary hover:text-primary/80 transition-colors"
      >
        <Sparkles className="w-3.5 h-3.5" />
        {t.account.aboutAccountLink}
      </Link>
    </div>
  );
}

// ── Dashboard shell ───────────────────────────────────────────────────────────

function Dashboard({ profile, onLogout, onSessionExpired }: {
  profile: UserProfile;
  onLogout: () => void;
  onSessionExpired: () => void;
}) {
  const { t } = useLanguage();
  return (
    <div className="container mx-auto px-4 py-16 max-w-5xl">
      {/* Header */}
      <div className="flex items-start justify-between mb-12 border-b border-white/10 pb-8">
        <div>
          <p className="text-xs tracking-[0.15em] uppercase text-muted-foreground mb-1">{t.account.welcomeBack}</p>
          <h1 className="font-serif text-4xl">{profile.firstName} {profile.lastName}</h1>
          <p className="text-sm text-muted-foreground mt-1 font-light">{profile.email}</p>
          <p className="text-xs tracking-[0.15em] uppercase text-primary mt-2">{profile.loyaltyTier?.replace("_", " ")}</p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="flex items-center gap-2 text-xs tracking-widest uppercase text-muted-foreground hover:text-foreground transition-colors mt-1"
        >
          <LogOut className="w-3.5 h-3.5" />
          {t.account.signOut}
        </button>
      </div>

      <Tabs defaultValue="about">
        <TabsList className="bg-transparent border-b border-white/10 rounded-none w-full justify-start gap-0 h-auto pb-0 mb-10 overflow-x-auto flex-nowrap">
          {[
            { value: "about",     icon: Sparkles,       label: t.account.tabAbout, highlight: true },
            { value: "profile",   icon: User,           label: t.account.tabProfile },
            { value: "orders",    icon: Package,        label: t.account.tabOrders },
            { value: "concierge", icon: MessageSquare,  label: t.account.tabConciergeHistory },
            { value: "security",  icon: Shield,         label: t.account.tabSecurity },
          ].map(({ value, icon: Icon, label, highlight }) => (
            <TabsTrigger
              key={value}
              value={value}
              className={`rounded-none border-b-2 border-transparent data-[state=active]:border-primary data-[state=active]:bg-transparent bg-transparent px-5 pb-3 text-xs tracking-[0.15em] uppercase flex items-center gap-2 ${
                highlight
                  ? "text-primary/80 hover:text-primary data-[state=active]:text-primary"
                  : "text-muted-foreground data-[state=active]:text-foreground"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value="profile">
          <ProfileTab profile={profile} />
        </TabsContent>

        <TabsContent value="orders">
          <OrdersTab profile={profile} onSessionExpired={onSessionExpired} />
        </TabsContent>

        <TabsContent value="concierge">
          <ConciergeHistoryTab profile={profile} onSessionExpired={onSessionExpired} />
        </TabsContent>

        <TabsContent value="security">
          <SecurityTab />
        </TabsContent>

        <TabsContent value="about">
          <AboutAccountTab />
        </TabsContent>
      </Tabs>
    </div>
  );
}

// ── Page root ─────────────────────────────────────────────────────────────────

export default function Account() {
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);
  // Showcase "Try the Demo" links arrive as /account?demo=1 and expect to be
  // signed in automatically. Read once at mount — this is a full navigation.
  const autoDemo =
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).get("demo") === "1";

  useEffect(() => {
    const p = loadProfile();
    if (p?.isLoggedIn) setProfile(p);
  }, []);

  function handleLogin(p: UserProfile) {
    persistProfile(p);
    setSessionExpired(false);
    setProfile(p);
    // Drop ?demo=1 so a later refresh of /account doesn't sign in a new
    // random client on top of this session.
    if (typeof window !== "undefined" && window.location.search) {
      window.history.replaceState(null, "", window.location.pathname);
    }
  }

  function handleLogout() {
    const p = loadProfile();
    // accessToken must be cleared, not just isLoggedIn — the concierge
    // widget/page check the token directly (getAccessToken()) rather than
    // this flag, so leaving a stale token in storage kept them acting
    // signed-in even after a deliberate sign-out.
    if (p) { persistProfile({ ...p, isLoggedIn: false, accessToken: undefined }); }
    setProfile(null);
  }

  // Shared by the proactive expiry timer below and by any tab that gets a
  // 401 from an authenticated call — previously a 401 just left a dead-end
  // "Session expired" message sitting in whichever tab happened to make the
  // failing request, with the rest of the page still acting as if signed in.
  const handleSessionExpired = useCallback(() => {
    const p = loadProfile();
    if (p) { persistProfile({ ...p, isLoggedIn: false, accessToken: undefined }); }
    setProfile(null);
    setSessionExpired(true);
  }, []);

  useEffect(() => {
    if (!profile?.accessToken) return;
    const expiryMs = getTokenExpiryMs(profile.accessToken);
    if (expiryMs === null) return;
    const msRemaining = expiryMs - Date.now();
    if (msRemaining <= 0) {
      handleSessionExpired();
      return;
    }
    const timer = setTimeout(handleSessionExpired, msRemaining);
    return () => clearTimeout(timer);
  }, [profile?.accessToken, handleSessionExpired]);

  if (!profile?.isLoggedIn) {
    return <AuthView onLogin={handleLogin} sessionExpired={sessionExpired} autoDemo={autoDemo} />;
  }

  return <Dashboard profile={profile} onLogout={handleLogout} onSessionExpired={handleSessionExpired} />;
}
