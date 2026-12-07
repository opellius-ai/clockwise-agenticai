import type { DebugInfo, GuardrailConfig, SafeguardDebug } from "@workspace/api-client-react";
import { useLanguage } from "@/lib/i18n/context";
import { GUARDRAIL_STRATEGIES, strategyUsesDecisionModel, type GuardrailStrategyChoice } from "@/hooks/use-concierge-conversation";
import { categoryItems } from "@/lib/category-display";

type CheckKind = "content" | "promptInjection";

/**
 * Debug-mode line showing one guardrail check's verdict on a message: which
 * check (content safety or prompt injection), model, verdict, category codes
 * with their names, which path answered (decision model, LLM, agent), the
 * action taken, and latency.
 * Rendered above the collapsible tool trace so the category is visible
 * without expanding the panel.
 */
export function SafeguardDebugLine({
  safeguard,
  kind,
  config,
  className = "",
}: {
  safeguard: SafeguardDebug;
  kind: CheckKind;
  config?: GuardrailConfig | null;
  className?: string;
}) {
  const { t } = useLanguage();
  const c = t.concierge;

  const tone = safeguard.blocked
    ? "text-red-400"
    : safeguard.wouldBlock || safeguard.verdict === "unsafe" || safeguard.verdict === "error" || safeguard.verdict === "unknown"
      ? "text-amber-400"
      : "text-foreground/60";

  // With the agent strategy the agent has already run when the verdict is read.
  const afterAgent = safeguard.route === "agent";
  const action = safeguard.blocked
    ? afterAgent ? c.safeguardBlockedAfterAgent : c.safeguardBlocked
    : safeguard.wouldBlock
      ? c.safeguardWouldBlock
      : afterAgent ? c.safeguardAllowedByAgent : c.safeguardAllowed;
  const route = c.safeguardRoute(safeguard.route ?? "classifier", safeguard.confidence, safeguard.decisionModel);

  // Safety S1-S14 and Security as OWASP risks (a GS category shown as its OWASP risk).
  const categories = categoryItems(safeguard, kind, c);

  const label = kind === "content" ? c.safeguardLabel : c.injectionGuardLabel;
  const verdict = kind === "promptInjection" && safeguard.verdict === "unsafe" ? c.injectionDetected : c.safeguardVerdict(safeguard.verdict);

  // Decision / hybrid strategies: the probability against the thresholds that applied
  // (a backup decision model brings its own, and is named), then what followed:
  // kept by the decision model, or transferred to the LLM.
  const showDetail = (safeguard.route === "decision" || safeguard.route === "llm") && !!safeguard.decisionModel;
  const detail = showDetail
    ? c.decisionDetail({
        decisionModel: safeguard.decisionModel ?? "",
        configModel: config?.decisionModel ?? null,
        p: safeguard.pUnsafe ?? null,
        safeT: safeguard.thresholdSafe ?? null,
        unsafeT: safeguard.thresholdUnsafe ?? null,
        handoff: safeguard.handoff ?? null,
        llm: safeguard.model,
      })
    : "";

  return (
    <div className={`${tone} ${className}`}>
      <span className="tracking-wide">
        {label} · {safeguard.model} · {verdict}
      </span>
      {safeguard.categories.length > 0 && (
        <span>
          {" — "}
          {categories.map((item) => item.text).join(", ")}
        </span>
      )}
      <span className="text-foreground/50">
        {" · "}
        {route ? `${route} · ` : ""}
        {action} · {safeguard.latencyMs} ms
      </span>
      {detail && (
        <div className={safeguard.handoff ? "text-sky-400/80 pl-3" : "text-foreground/40 pl-3"}>{detail}</div>
      )}
    </div>
  );
}

/** Both guardrail checks for one message, in a fixed order, after the strategy used. */
export function SafeguardDebugLines({ debug, className = "" }: { debug: DebugInfo; className?: string }) {
  const { t } = useLanguage();
  return (
    <>
      {debug.guardrailStrategy && (
        <div className={`text-foreground/50 ${className}`}>
          {t.concierge.guardrailStrategyLabel} · {t.concierge.guardrailStrategyName(debug.guardrailStrategy)}
          {debug.guardrailConfig && ` · ${t.concierge.guardrailSetup(debug.guardrailConfig, debug.model)}`}
        </div>
      )}
      {debug.safeguard && (
        <SafeguardDebugLine safeguard={debug.safeguard} kind="content" config={debug.guardrailConfig} className={className} />
      )}
      {debug.promptInjection && (
        <SafeguardDebugLine
          safeguard={debug.promptInjection}
          kind="promptInjection"
          config={debug.guardrailConfig}
          className={className}
        />
      )}
    </>
  );
}

/**
 * Debug mode only: choose the guardrail strategy for the next messages.
 * "" sends nothing, so the server's GUARDRAIL_STRATEGY applies. The server
 * honours the choice only when GUARDRAIL_ALLOW_OVERRIDE=true.
 */
export function GuardrailStrategySelect({
  value,
  onChange,
  shared,
  onSharedChange,
  className = "",
}: {
  value: GuardrailStrategyChoice;
  onChange: (value: GuardrailStrategyChoice) => void;
  /** Decision / hybrid: both gates in one request to the decision model (shown for those two only). */
  shared?: boolean;
  onSharedChange?: (value: boolean) => void;
  className?: string;
}) {
  const { t } = useLanguage();
  const c = t.concierge;
  return (
    <div className={`flex flex-wrap items-center gap-x-3 gap-y-1 ${className}`}>
    <label className="flex items-center gap-2">
      <span className="text-[11px] tracking-[0.25em] uppercase text-muted-foreground/50">{c.guardrailStrategyLabel}</span>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value as GuardrailStrategyChoice)}
        className="bg-transparent border border-white/10 rounded px-1.5 py-0.5 text-[11px] text-foreground/80 focus:outline-none focus:border-primary/50"
      >
        <option value="" className="bg-background">{c.guardrailStrategyDefault}</option>
        {GUARDRAIL_STRATEGIES.map((s) => (
          <option key={s} value={s} className="bg-background">
            {c.guardrailStrategyName(s)}
          </option>
        ))}
      </select>
    </label>
    {onSharedChange && strategyUsesDecisionModel(value) && (
      <label className="flex items-center gap-1.5 text-[11px] text-muted-foreground/70" title={c.guardrailSharedHint}>
        <input
          type="checkbox"
          checked={!!shared}
          onChange={(e) => onSharedChange(e.target.checked)}
          className="accent-primary"
        />
        {c.guardrailSharedLabel}
      </label>
    )}
    </div>
  );
}
