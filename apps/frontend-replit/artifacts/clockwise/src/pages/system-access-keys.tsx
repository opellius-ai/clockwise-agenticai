import { useState, useEffect, useCallback } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { KeyRound, Copy, Check, Inbox } from "lucide-react";

// Hidden — not linked from the header nav. Reachable only by direct URL,
// and gated by its own X-Admin-Key, a third trust domain separate from
// both customer auth and the site-wide access gate (see app/api/admin_access.py).

const ADMIN_KEY_STORAGE = "clockwise_admin_key";
const ADMIN_KEY_SESSION_TTL_MS = 60 * 60 * 1000;

type AdminKeySession = {
  key: string;
  expiresAt: number;
};

function loadAdminKeySession(): AdminKeySession | null {
  try {
    const raw = localStorage.getItem(ADMIN_KEY_STORAGE);
    if (!raw) return null;

    const parsed = JSON.parse(raw) as Partial<AdminKeySession>;
    if (
      typeof parsed.key !== "string" ||
      typeof parsed.expiresAt !== "number" ||
      parsed.expiresAt <= Date.now()
    ) {
      localStorage.removeItem(ADMIN_KEY_STORAGE);
      return null;
    }
    return { key: parsed.key, expiresAt: parsed.expiresAt };
  } catch {
    // This also clears the legacy format, which stored the raw key forever.
    try {
      localStorage.removeItem(ADMIN_KEY_STORAGE);
    } catch {
      // localStorage unavailable
    }
    return null;
  }
}

type AccessKey = {
  id: number;
  keyValue: string;
  label: string | null;
  createdAt: string;
  disabled: boolean;
  disabledAt: string | null;
  firstUsedAt: string | null;
  lastUsedAt: string | null;
  useCount: number;
  expiresAt: string | null;
};

type AccessRequest = {
  id: number;
  name: string | null;
  email: string;
  requestedAt: string;
  status: "pending" | "approved" | "rejected";
  reviewedAt: string | null;
  issuedKeyId: number | null;
};

const VALIDITY_OPTIONS: { label: string; seconds: number | null }[] = [
  { label: "1 day", seconds: 86400 },
  { label: "3 days", seconds: 3 * 86400 },
  { label: "7 days", seconds: 7 * 86400 },
  { label: "30 days", seconds: 30 * 86400 },
  { label: "No expiry", seconds: null },
];

// Quick actions on an existing key. Additive — extending a key that's still
// far from expiring pushes further out from that date, not from today; see
// repo.extend_validity. "No expiry" clears expires_at entirely.
const EXTEND_OPTIONS: { label: string; title: string; seconds: number | null }[] = [
  { label: "+7d", title: "Extend by 7 days", seconds: 7 * 86400 },
  { label: "+30d", title: "Extend by 30 days", seconds: 30 * 86400 },
  { label: "No expiry", title: "Clear the expiry — this key will never expire", seconds: null },
];

function fmtDate(iso: string) {
  const d = new Date(iso);
  return isNaN(d.getTime())
    ? iso
    : d.toLocaleString("en-GB", { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function SystemAccessKeys() {
  const [adminSession, setAdminSession] = useState<AdminKeySession | null>(loadAdminKeySession);
  const adminKey = adminSession?.key ?? null;
  const [inputKey, setInputKey] = useState("");
  const [authError, setAuthError] = useState("");
  const [authLoading, setAuthLoading] = useState(false);

  const [keys, setKeys] = useState<AccessKey[]>([]);
  const [loading, setLoading] = useState(false);
  const [listError, setListError] = useState("");

  const [newLabel, setNewLabel] = useState("");
  const [newKeyValue, setNewKeyValue] = useState("");
  const [newValidity, setNewValidity] = useState<number | null>(7 * 86400);
  const [creating, setCreating] = useState(false);
  const [justCreated, setJustCreated] = useState<AccessKey | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [extendingId, setExtendingId] = useState<number | null>(null);
  const [expandedUsesId, setExpandedUsesId] = useState<number | null>(null);
  const [uses, setUses] = useState<Record<number, string[]>>({});
  const [usesLoading, setUsesLoading] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [purgingDisabled, setPurgingDisabled] = useState(false);

  const [requests, setRequests] = useState<AccessRequest[]>([]);
  const [requestsLoading, setRequestsLoading] = useState(false);
  const [requestsError, setRequestsError] = useState("");
  const [reviewingId, setReviewingId] = useState<number | null>(null);
  const [reviewValidity, setReviewValidity] = useState<number | null>(604800);

  const disabledCount = keys.filter((k) => k.disabled).length;

  function lock() {
    setAdminSession(null);
    try {
      localStorage.removeItem(ADMIN_KEY_STORAGE);
    } catch {
      // localStorage unavailable — session just won't survive a reload.
    }
  }

  useEffect(() => {
    if (!adminSession) return;
    const remaining = adminSession.expiresAt - Date.now();
    if (remaining <= 0) {
      lock();
      return;
    }
    const timeout = window.setTimeout(lock, remaining);
    return () => window.clearTimeout(timeout);
  }, [adminSession]);

  const fetchKeys = useCallback(async (key: string) => {
    setLoading(true);
    setListError("");
    try {
      const res = await fetch("/api/admin/access-keys", { headers: { "X-Admin-Key": key } });
      if (res.status === 401) {
        lock();
        setAuthError("Admin key rejected. Enter it again.");
        return;
      }
      if (!res.ok) {
        setListError("Unable to load access keys.");
        return;
      }
      setKeys(await res.json());
    } catch {
      setListError("Unable to reach the admin service.");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchRequests = useCallback(async (key: string) => {
    setRequestsLoading(true);
    setRequestsError("");
    try {
      const res = await fetch("/api/admin/access-requests", { headers: { "X-Admin-Key": key } });
      if (!res.ok) {
        setRequestsError("Unable to load access requests.");
        return;
      }
      setRequests(await res.json());
    } catch {
      setRequestsError("Unable to reach the admin service.");
    } finally {
      setRequestsLoading(false);
    }
  }, []);

  useEffect(() => {
    if (adminKey) {
      fetchKeys(adminKey);
      fetchRequests(adminKey);
    }
  }, [adminKey, fetchKeys, fetchRequests]);

  async function handleUnlock(e: React.FormEvent) {
    e.preventDefault();
    setAuthError("");
    setAuthLoading(true);
    try {
      const res = await fetch("/api/admin/access-keys", { headers: { "X-Admin-Key": inputKey } });
      if (!res.ok) {
        setAuthError("Invalid admin key.");
        return;
      }
      setKeys(await res.json());
      const session = {
        key: inputKey,
        expiresAt: Date.now() + ADMIN_KEY_SESSION_TTL_MS,
      };
      try {
        localStorage.setItem(ADMIN_KEY_STORAGE, JSON.stringify(session));
      } catch {
        // localStorage unavailable — key just won't survive a reload.
      }
      setAdminSession(session);
    } catch {
      setAuthError("Unable to reach the admin service.");
    } finally {
      setAuthLoading(false);
    }
  }

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!adminKey) return;
    setCreating(true);
    setJustCreated(null);
    setListError("");
    try {
      const res = await fetch("/api/admin/access-keys", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Admin-Key": adminKey },
        body: JSON.stringify({
          label: newLabel || null,
          validitySeconds: newValidity,
          keyValue: newKeyValue.trim() || null,
        }),
      });
      if (!res.ok) {
        // Surface the server's reason — 409 "already exists", 422 validation.
        const detail = (await res.json().catch(() => null))?.detail;
        setListError(typeof detail === "string" ? detail : "Unable to create a new key.");
        return;
      }
      const created: AccessKey = await res.json();
      setJustCreated(created);
      setNewLabel("");
      setNewKeyValue("");
      setKeys((prev) => [created, ...prev]);
    } catch {
      setListError("Unable to reach the admin service.");
    } finally {
      setCreating(false);
    }
  }

  async function toggleDisabled(k: AccessKey) {
    if (!adminKey) return;
    try {
      const res = await fetch(`/api/admin/access-keys/${k.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json", "X-Admin-Key": adminKey },
        body: JSON.stringify({ disabled: !k.disabled }),
      });
      if (!res.ok) return;
      const updated: AccessKey = await res.json();
      setKeys((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    } catch {
      // Silently ignore — the toggle button just won't reflect the change.
    }
  }

  // Hard-delete — only offered on keys that are already disabled, so an
  // active share link can't be destroyed by a mis-click. Irreversible: the
  // row and its redemption log are gone from Postgres for good.
  async function handleDelete(k: AccessKey) {
    if (!adminKey) return;
    if (
      !window.confirm(
        `Permanently delete this key${k.label ? ` (“${k.label}”)` : ""}? This can't be undone.`,
      )
    )
      return;
    setDeletingId(k.id);
    setListError("");
    try {
      const res = await fetch(`/api/admin/access-keys/${k.id}`, {
        method: "DELETE",
        headers: { "X-Admin-Key": adminKey },
      });
      if (!res.ok) {
        setListError(
          res.status === 409
            ? "Disable the key before deleting it."
            : "Unable to delete that key.",
        );
        return;
      }
      setKeys((prev) => prev.filter((x) => x.id !== k.id));
    } catch {
      setListError("Unable to reach the admin service.");
    } finally {
      setDeletingId(null);
    }
  }

  async function handlePurgeDisabled() {
    if (!adminKey || disabledCount === 0) return;
    if (
      !window.confirm(
        `Permanently delete all ${disabledCount} disabled key${
          disabledCount === 1 ? "" : "s"
        }? This can't be undone.`,
      )
    )
      return;
    setPurgingDisabled(true);
    setListError("");
    try {
      const res = await fetch("/api/admin/access-keys/disabled", {
        method: "DELETE",
        headers: { "X-Admin-Key": adminKey },
      });
      if (!res.ok) {
        setListError("Unable to purge disabled keys.");
        return;
      }
      setKeys((prev) => prev.filter((k) => !k.disabled));
    } catch {
      setListError("Unable to reach the admin service.");
    } finally {
      setPurgingDisabled(false);
    }
  }

  async function handleExtend(k: AccessKey, extendSeconds: number | null) {
    if (!adminKey) return;
    setExtendingId(k.id);
    try {
      const res = await fetch(`/api/admin/access-keys/${k.id}/extend`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Admin-Key": adminKey },
        body: JSON.stringify({ extendSeconds }),
      });
      if (!res.ok) return;
      const updated: AccessKey = await res.json();
      setKeys((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    } catch {
      // Silently ignore — the expiry shown just won't reflect the change.
    } finally {
      setExtendingId(null);
    }
  }

  // Lazy — the full log is only fetched the first time a key's row is
  // expanded, not for every key up front.
  async function toggleUses(k: AccessKey) {
    if (expandedUsesId === k.id) {
      setExpandedUsesId(null);
      return;
    }
    setExpandedUsesId(k.id);
    if (uses[k.id] || !adminKey) return;
    setUsesLoading(k.id);
    try {
      const res = await fetch(`/api/admin/access-keys/${k.id}/uses`, {
        headers: { "X-Admin-Key": adminKey },
      });
      if (!res.ok) return;
      const data: { usedAt: string }[] = await res.json();
      setUses((prev) => ({ ...prev, [k.id]: data.map((u) => u.usedAt) }));
    } catch {
      // Leave the panel empty rather than show a stale/partial log.
    } finally {
      setUsesLoading(null);
    }
  }

  async function handleApprove(r: AccessRequest) {
    if (!adminKey) return;
    try {
      const res = await fetch(`/api/admin/access-requests/${r.id}/approve`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Admin-Key": adminKey },
        body: JSON.stringify({ validitySeconds: reviewValidity }),
      });
      if (!res.ok) {
        setRequestsError("Unable to approve that request.");
        return;
      }
      const updated: AccessRequest = await res.json();
      setRequests((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
      setReviewingId(null);
      fetchKeys(adminKey);
    } catch {
      setRequestsError("Unable to reach the admin service.");
    }
  }

  async function handleReject(r: AccessRequest) {
    if (!adminKey) return;
    try {
      const res = await fetch(`/api/admin/access-requests/${r.id}/reject`, {
        method: "POST",
        headers: { "X-Admin-Key": adminKey },
      });
      if (!res.ok) {
        setRequestsError("Unable to reject that request.");
        return;
      }
      const updated: AccessRequest = await res.json();
      setRequests((prev) => prev.map((x) => (x.id === updated.id ? updated : x)));
    } catch {
      setRequestsError("Unable to reach the admin service.");
    }
  }

  function copyLink(k: AccessKey) {
    const link = `${window.location.origin}/?access_key=${k.keyValue}`;
    navigator.clipboard
      ?.writeText(link)
      .then(() => {
        setCopiedId(k.id);
        setTimeout(() => setCopiedId(null), 2000);
      })
      .catch(() => {});
  }

  if (!adminKey) {
    return (
      <div className="container mx-auto px-4 py-24 max-w-md">
        <div className="flex items-center gap-3 mb-8">
          <KeyRound className="w-6 h-6 text-primary" />
          <h1 className="font-serif text-2xl">Access Key Admin</h1>
        </div>
        <form onSubmit={handleUnlock} className="space-y-4">
          <Input
            type="password"
            placeholder="Admin key"
            value={inputKey}
            onChange={(e) => setInputKey(e.target.value)}
            className="rounded-none bg-background border-white/20 h-11 text-sm"
          />
          {authError && <p className="text-xs text-destructive">{authError}</p>}
          <Button
            type="submit"
            disabled={authLoading || !inputKey}
            className="w-full rounded-none h-11 tracking-widest uppercase text-sm bg-primary text-primary-foreground hover:bg-primary/90"
          >
            {authLoading ? "Checking…" : "Unlock"}
          </Button>
        </form>
      </div>
    );
  }

  return (
    <div className="container mx-auto px-4 py-16 max-w-3xl">
      <div className="flex items-center justify-between gap-4 mb-4 border-b border-white/10 pb-6">
        <div className="flex items-center gap-3">
          <KeyRound className="w-6 h-6 text-primary" />
          <h1 className="font-serif text-2xl">Access Key Admin</h1>
        </div>
        <button
          type="button"
          onClick={lock}
          className="text-xs tracking-widest uppercase text-muted-foreground hover:text-foreground transition-colors"
        >
          Lock
        </button>
      </div>

      <p className="text-sm text-muted-foreground font-light mb-10 max-w-xl">
        Manages additional shareable site-access keys, stored in Postgres. The
        master key in{" "}
        <code className="text-xs bg-secondary/60 px-1.5 py-0.5">SITE_ACCESS_API_KEY</code> is
        separate and always keeps working, even if every key below is disabled.
        This admin session locks automatically after one hour.
      </p>

      <form onSubmit={handleCreate} className="space-y-3 mb-6">
        <div className="flex flex-col sm:flex-row gap-3">
          <Input
            placeholder='Label (optional) — e.g. "Recruiter link, Aug 2026"'
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            className="rounded-none bg-background border-white/20 h-11 text-sm flex-1"
          />
          <select
            value={newValidity ?? ""}
            onChange={(e) => setNewValidity(e.target.value ? Number(e.target.value) : null)}
            className="rounded-none bg-background border border-white/20 h-11 text-sm px-3 shrink-0"
          >
            {VALIDITY_OPTIONS.map((opt) => (
              <option key={opt.label} value={opt.seconds ?? ""}>
                {opt.label}
              </option>
            ))}
          </select>
        </div>
        <div className="flex flex-col sm:flex-row gap-3">
          <Input
            placeholder="Key value (optional) — leave blank to generate a random one"
            value={newKeyValue}
            onChange={(e) => setNewKeyValue(e.target.value)}
            spellCheck={false}
            autoComplete="off"
            autoCapitalize="off"
            className="rounded-none bg-background border-white/20 h-11 text-sm flex-1 font-mono"
          />
          <Button
            type="submit"
            disabled={creating}
            className="rounded-none h-11 px-6 tracking-widest uppercase text-xs bg-primary text-primary-foreground hover:bg-primary/90 shrink-0"
          >
            {creating
              ? newKeyValue.trim()
                ? "Adding…"
                : "Generating…"
              : newKeyValue.trim()
                ? "Add Key"
                : "Generate Key"}
          </Button>
        </div>
      </form>

      {justCreated && (
        <div className="border border-primary/30 bg-primary/5 p-4 mb-8 text-sm">
          <p className="text-[11px] tracking-widest uppercase text-primary mb-2">New key created</p>
          <p className="font-mono text-xs break-all select-text">{justCreated.keyValue}</p>
        </div>
      )}

      {/* Pending / recent requests */}
      <div className="mb-10">
        <div className="flex items-center gap-2 mb-4">
          <Inbox className="w-4 h-4 text-primary" />
          <h2 className="text-[11px] tracking-[0.2em] uppercase text-primary">Access Requests</h2>
        </div>
        {requestsError && <p className="text-xs text-destructive mb-3">{requestsError}</p>}
        {requestsLoading ? (
          <p className="text-sm text-muted-foreground animate-pulse">Loading requests…</p>
        ) : requests.length === 0 ? (
          <p className="text-sm text-muted-foreground font-light">No requests yet.</p>
        ) : (
          <div className="space-y-3">
            {requests.map((r) => (
              <div
                key={r.id}
                className={`border border-white/10 p-4 ${r.status !== "pending" ? "opacity-50" : ""}`}
              >
                <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{r.name || "(no name)"}</p>
                    <p className="text-xs text-muted-foreground truncate">{r.email}</p>
                    <p className="text-[11px] text-muted-foreground uppercase tracking-widest mt-1">
                      Requested {fmtDate(r.requestedAt)}
                      {r.status !== "pending"
                        ? ` · ${r.status === "approved" ? "Approved" : "Rejected"}${
                            r.reviewedAt ? " " + fmtDate(r.reviewedAt) : ""
                          }`
                        : ""}
                    </p>
                  </div>
                  {r.status === "pending" && (
                    <div className="flex items-center gap-2 shrink-0">
                      {reviewingId === r.id ? (
                        <>
                          <select
                            value={reviewValidity ?? ""}
                            onChange={(e) => setReviewValidity(e.target.value ? Number(e.target.value) : null)}
                            className="rounded-none bg-background border border-white/20 h-8 text-xs px-2"
                          >
                            {VALIDITY_OPTIONS.map((opt) => (
                              <option key={opt.label} value={opt.seconds ?? ""}>
                                {opt.label}
                              </option>
                            ))}
                          </select>
                          <Button
                            type="button"
                            size="sm"
                            onClick={() => handleApprove(r)}
                            className="rounded-none h-8 px-4 text-[11px] tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90"
                          >
                            Confirm
                          </Button>
                        </>
                      ) : (
                        <>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => setReviewingId(r.id)}
                            className="rounded-none h-8 px-4 text-[11px] tracking-widest uppercase border-primary/40 text-primary"
                          >
                            Approve
                          </Button>
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => handleReject(r)}
                            className="rounded-none h-8 px-4 text-[11px] tracking-widest uppercase border-white/20"
                          >
                            Reject
                          </Button>
                        </>
                      )}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex items-center justify-between gap-3 mb-4">
        <div className="flex items-center gap-2">
          <KeyRound className="w-4 h-4 text-primary" />
          <h2 className="text-[11px] tracking-[0.2em] uppercase text-primary">Issued Keys</h2>
        </div>
        {disabledCount > 0 && (
          <button
            type="button"
            onClick={handlePurgeDisabled}
            disabled={purgingDisabled}
            className="text-[11px] tracking-widest uppercase text-destructive/80 hover:text-destructive transition-colors disabled:opacity-50"
          >
            {purgingDisabled ? "Purging…" : `Purge ${disabledCount} disabled`}
          </button>
        )}
      </div>

      {listError && <p className="text-xs text-destructive mb-4">{listError}</p>}

      {loading ? (
        <p className="text-sm text-muted-foreground animate-pulse">Loading keys…</p>
      ) : keys.length === 0 ? (
        <p className="text-sm text-muted-foreground font-light">No additional keys yet.</p>
      ) : (
        <div className="space-y-3">
          {keys.map((k) => (
            <div
              key={k.id}
              className={`border border-white/10 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${k.disabled ? "opacity-50" : ""}`}
            >
              <div className="min-w-0">
                <p className="text-sm font-medium truncate">{k.label || "(no label)"}</p>
                <p className="text-[11px] font-mono text-muted-foreground/70 break-all select-text mt-1">
                  {k.keyValue}
                </p>
                <p className="text-[11px] text-muted-foreground uppercase tracking-widest mt-1">
                  Created {fmtDate(k.createdAt)}
                  {k.disabled && k.disabledAt ? ` · Disabled ${fmtDate(k.disabledAt)}` : ""}
                </p>
                <p className="text-[11px] text-muted-foreground/70 uppercase tracking-widest mt-1">
                  {k.useCount === 0
                    ? "Never used"
                    : `First access ${fmtDate(k.firstUsedAt!)} · Last access ${fmtDate(k.lastUsedAt!)} · ${k.useCount} total`}
                  {k.useCount > 1 && (
                    <button
                      type="button"
                      onClick={() => toggleUses(k)}
                      className="ml-2 text-primary/80 hover:text-primary normal-case tracking-normal underline underline-offset-4"
                    >
                      {expandedUsesId === k.id ? "Hide" : `Show all ${k.useCount}`}
                    </button>
                  )}
                </p>
                {expandedUsesId === k.id && (
                  <div className="mt-2 max-h-40 overflow-y-auto border border-white/10 bg-background/40 px-3 py-2 space-y-1">
                    {usesLoading === k.id ? (
                      <p className="text-[11px] text-muted-foreground animate-pulse">Loading…</p>
                    ) : (uses[k.id]?.length ?? 0) === 0 ? (
                      <p className="text-[11px] text-muted-foreground">No access log recorded for this key.</p>
                    ) : (
                      uses[k.id].map((ts, i) => (
                        <p key={i} className="text-[11px] font-mono text-muted-foreground/80">
                          {fmtDate(ts)}
                        </p>
                      ))
                    )}
                  </div>
                )}
                <p className="text-[11px] text-muted-foreground/70 uppercase tracking-widest mt-1">
                  {k.expiresAt ? `Expires ${fmtDate(k.expiresAt)}` : "No expiry"}
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0 flex-wrap justify-end">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => copyLink(k)}
                  className="rounded-none h-8 px-3 text-[11px] tracking-widest uppercase border-white/20"
                >
                  {copiedId === k.id ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => toggleDisabled(k)}
                  className={`rounded-none h-8 px-4 text-[11px] tracking-widest uppercase ${
                    k.disabled ? "border-primary/40 text-primary" : "border-white/20"
                  }`}
                >
                  {k.disabled ? "Enable" : "Disable"}
                </Button>
                {k.disabled && (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={deletingId === k.id}
                    onClick={() => handleDelete(k)}
                    className="rounded-none h-8 px-4 text-[11px] tracking-widest uppercase border-destructive/40 text-destructive hover:bg-destructive/10"
                  >
                    {deletingId === k.id ? "Deleting…" : "Delete"}
                  </Button>
                )}
                <div className="flex items-center gap-1 border-l border-white/10 pl-2 ml-1">
                  {EXTEND_OPTIONS.map((opt) => (
                    <Button
                      key={opt.label}
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={extendingId === k.id}
                      title={opt.title}
                      onClick={() => handleExtend(k, opt.seconds)}
                      className="rounded-none h-8 px-2.5 text-[10px] tracking-widest uppercase border-white/20"
                    >
                      {opt.label}
                    </Button>
                  ))}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
