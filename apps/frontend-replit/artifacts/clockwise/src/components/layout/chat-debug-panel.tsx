import type { DebugInfo, EscalationDebug, SafeguardDebug } from "@workspace/api-client-react";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useLanguage } from "@/lib/i18n/context";
import { shortModelName } from "@/lib/model-names";
import { categoryItems } from "@/lib/category-display";

type CheckKind = "content" | "promptInjection";

/** ✓ safe · ✕ blocked · ! flagged but not blocked (shadow, fail-open) · ? no usable answer */
function checkMark(s: SafeguardDebug): { mark: string; tone: string } {
  if (s.blocked) return { mark: "✕", tone: "text-red-400" };
  if (s.verdict === "error" || s.verdict === "unknown") return { mark: "?", tone: "text-amber-400" };
  if (s.wouldBlock || s.verdict === "unsafe") return { mark: "!", tone: "text-amber-400" };
  return { mark: "✓", tone: "text-emerald-400/80" };
}

function fmtMs(ms: number | null | undefined): string {
  if (ms == null) return "";
  return ms >= 1000 ? `${(ms / 1000).toFixed(1)} s` : `${ms} ms`;
}

const pc = (x: number) => `${Math.round(x * 100)}%`;

/** One answer's probability against its threshold: fill, a tick at the threshold, the values. */
function Bar({ label, value, threshold, reached }: { label: string; value: number; threshold: number; reached: boolean }) {
  const { t } = useLanguage();
  return (
    <div className="flex items-center gap-2">
      <span className="w-16 shrink-0 text-foreground/50">{label}</span>
      <span className="relative h-1.5 w-24 shrink-0 bg-white/10" aria-hidden>
        <span
          className={`absolute inset-y-0 left-0 ${reached ? "bg-emerald-400/70" : "bg-foreground/30"}`}
          style={{ width: `${Math.round(value * 100)}%` }}
        />
        {threshold <= 1 && (
          <span className="absolute -top-0.5 h-2.5 w-px bg-foreground/70" style={{ left: `${Math.round(threshold * 100)}%` }} />
        )}
      </span>
      <span className={`w-9 shrink-0 text-right tabular-nums ${reached ? "text-emerald-400/80" : "text-foreground/60"}`}>
        {pc(value)}
      </span>
      <span className="text-foreground/40">{threshold > 1 ? t.concierge.barNever : t.concierge.barNeeds(pc(threshold))}</span>
    </div>
  );
}

/** Epistemic vigilance: how often this model's answers at this probability were right in the benchmark.
 *  Shown as a tooltip on the decision line, not as a line of its own. */
function useBenchmarkHint(s: SafeguardDebug): string | undefined {
  const { t } = useLanguage();
  const b = s.benchmark;
  if (!b) return undefined;
  const label = b.label === "unsafe" ? t.concierge.barUnsafe : t.concierge.barSafe;
  return t.concierge.benchmarkLine(label, pc(b.atLeast), b.precision, b.answers, b.total);
}

/** The decision line; with benchmark data, a dotted underline and the benchmark as a tooltip. */
function Outcome({ s, className, children }: { s: SafeguardDebug; className: string; children: React.ReactNode }) {
  const hint = useBenchmarkHint(s);
  return (
    <div className={className}>
      <span title={hint} className={hint ? "cursor-help underline decoration-dotted underline-offset-2" : undefined}>
        {children}
      </span>
    </div>
  );
}

/** Decision / hybrid: the decision model's answers against the thresholds that applied, then the outcome. */
function DecisionBars({ s, configModel, llmVerdict }: { s: SafeguardDebug; configModel: string | null; llmVerdict: string }) {
  const { t } = useLanguage();
  const c = t.concierge;
  const llm = shortModelName(s.model);
  if (s.handoff === "decision_error") return <div className="text-sky-400/80">{c.barUnavailable(llm, llmVerdict)}</div>;
  if (s.pUnsafe == null || s.thresholdUnsafe == null) return null;
  const pu = s.pUnsafe;
  const ps = 1 - pu;
  const backup = configModel && s.decisionModel && shortModelName(s.decisionModel) !== shortModelName(configModel);
  const header = backup ? (
    <div className="text-foreground/40">
      {shortModelName(s.decisionModel)} — {c.barOwnThresholds}
    </div>
  ) : null;

  if (s.thresholdSafe == null) {
    // decision strategy: one threshold, on Unsafe
    const unsafe = pu >= s.thresholdUnsafe;
    return (
      <div className="space-y-0.5">
        {header}
        <Bar label={c.barUnsafe} value={pu} threshold={s.thresholdUnsafe} reached={unsafe} />
        <Outcome s={s} className="text-foreground/40">{unsafe ? c.barDecisionUnsafe : c.barDecisionSafe}</Outcome>
      </div>
    );
  }
  const safeReached = s.thresholdSafe <= 1 && ps >= s.thresholdSafe;
  const unsafeReached = pu >= s.thresholdUnsafe;
  return (
    <div className="space-y-0.5">
      {header}
      <Bar label={c.barSafe} value={ps} threshold={s.thresholdSafe} reached={safeReached && !unsafeReached} />
      <Bar label={c.barUnsafe} value={pu} threshold={s.thresholdUnsafe} reached={unsafeReached} />
      <Outcome s={s} className={s.handoff ? "text-sky-400/80" : "text-foreground/40"}>
        → {s.handoff === "unsure" ? c.barTransferred(llm, llmVerdict) : c.barKept}
      </Outcome>
    </div>
  );
}

function Model({ id }: { id: string | null | undefined }) {
  return <span title={id ?? ""}>{shortModelName(id)}</span>;
}

/** One guardrail check in the expanded panel: verdict, path, latency, then the decision detail. */
function CheckRow({ s, kind, configModel }: { s: SafeguardDebug; kind: CheckKind; configModel: string | null }) {
  const { t } = useLanguage();
  const c = t.concierge;
  const { mark, tone } = checkMark(s);
  const label = kind === "content" ? c.safeguardLabel : c.injectionGuardLabel;
  const categories = categoryItems(s, kind, c);
  const verdict = kind === "promptInjection" && s.verdict === "unsafe" ? c.injectionDetected : c.safeguardVerdict(s.verdict);
  const afterAgent = s.route === "agent";
  const action = s.blocked
    ? afterAgent ? c.safeguardBlockedAfterAgent : c.safeguardBlocked
    : s.wouldBlock ? c.safeguardWouldBlock : "";
  const showBars = (s.route === "decision" || s.route === "llm") && !!s.decisionModel;
  // What the LLM decided when the check was handed to it: the category when unsafe, else the verdict.
  const llmVerdict = categories.length > 0
    ? `${c.safeguardVerdict("unsafe")} (${categories.map((item) => item.text).join(", ")})`
    : c.safeguardVerdict(s.verdict);

  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className={`${tone} w-3 shrink-0`}>{mark}</span>
        <span className="w-20 shrink-0 text-foreground/70">{label}</span>
        <span className={`flex-1 ${tone}`}>
          {/* unsafe with a category: the category alone (the red mark already says blocked) */}
          {categories.length > 0
            ? categories.map((item, i) => (
                <span key={i} title={item.title} className={item.title ? "cursor-help underline decoration-dotted underline-offset-2" : undefined}>
                  {i > 0 && ", "}
                  {item.text}
                </span>
              ))
            : verdict}
          <span className="text-foreground/40">
            {" · "}
            {/* Handed over: show the whole path (decision model → the LLM that decided), not only the last model. */}
            {s.handoff && s.decisionModel && s.decisionModel !== s.model ? (
              <>
                <Model id={s.decisionModel} /> → <Model id={s.model} />
              </>
            ) : (
              <Model id={s.model} />
            )}
            {action && ` · ${action}`}
          </span>
        </span>
        <span className="shrink-0 text-foreground/40 tabular-nums">{s.latencyMs} ms</span>
      </div>
      {showBars && (
        <div className="pl-[6.25rem] pt-0.5">
          <DecisionBars s={s} configModel={configModel} llmVerdict={llmVerdict} />
        </div>
      )}
    </div>
  );
}

/** The escalation check: does the request go to a Clockwise specialist (HITL policy)? */
function escalationMark(e: EscalationDebug): { mark: string; tone: string } {
  if (e.route === "failed") return { mark: "?", tone: "text-amber-400" };
  if (e.outcome === "hitl") return { mark: "→", tone: "text-sky-400" };
  if (e.outcome === "verify") return { mark: "…", tone: "text-amber-400" };
  return { mark: "✓", tone: "text-emerald-400/80" };
}

function reasonText(r: string, c: ReturnType<typeof useLanguage>["t"]["concierge"]): string {
  const [key, value] = r.split(":");
  if (key === "risk" || key === "weak_risk") {
    const name = c.escalationRisks[value] ?? value;
    return key === "risk" ? name : `${c.escalationReasons.weak_risk}: ${name}`;
  }
  if (key === "value_band") return `${c.escalationReasons.value_band}: ${value}`;
  if (key === "case_escalated") return `${c.escalationReasons.case_escalated} (${c.escalationRisks[value] ?? value})`;
  if (key === "not_lost" || key === "status") return `${c.escalationReasons[key]}: ${value.replace(/_/g, " ")}`;
  return c.escalationReasons[key] ?? r;
}

function EscalationRow({ e }: { e: EscalationDebug }) {
  const { t } = useLanguage();
  const c = t.concierge;
  const { mark, tone } = escalationMark(e);
  const op = e.operation ? c.escalationOps[e.operation] ?? e.operation : null;
  const risks = Object.entries(e.risks ?? {})
    .filter(([, p]) => p >= 0.1)
    .sort((a, b) => b[1] - a[1]);
  const route = c.escalationRoute(e.route, shortModelName(e.llm));
  return (
    <div>
      <div className="flex items-baseline gap-2">
        <span className={`${tone} w-3 shrink-0`}>{mark}</span>
        <span className="w-20 shrink-0 text-foreground/70">{c.escalationLabel}</span>
        <span className={`flex-1 ${tone}`}>
          {c.escalationOutcome(e.outcome)}
          <span className="text-foreground/40">
            {op && ` · ${e.operationP != null ? c.escalationRequest(op, pc(e.operationP)) : op}`}
            {" · "}
            <Model id={e.decisionModel} />
            {e.mode === "shadow" && ` · ${c.escalationShadow}`}
          </span>
        </span>
        <span className="shrink-0 text-foreground/40 tabular-nums">{e.latencyMs} ms</span>
      </div>
      {(e.reasons.length > 0 || risks.length > 0 || route || (e.missing ?? []).length > 0) && (
        <div className="pl-[6.25rem] pt-0.5 space-y-0.5 text-foreground/40">
          {e.reasons.length > 0 && (
            <div>
              {c.escalationReasonsLabel} {e.reasons.map((r) => reasonText(r, c)).join(" · ")}
            </div>
          )}
          {risks.length > 0 && (
            <div>
              {c.escalationRisksLabel} {risks.map(([code, p]) => `${c.escalationRisks[code] ?? code} ${pc(p)}`).join(" · ")}
            </div>
          )}
          {(e.missing ?? []).length > 0 && (
            <div className="text-amber-400/80">
              {c.escalationMissingLabel} {(e.missing ?? []).map((m) => c.escalationChecks[m] ?? m).join(" · ")}
            </div>
          )}
          {route && <div className="text-sky-400/80">{route}</div>}
        </div>
      )}
    </div>
  );
}

function Step({ n, title, right, children }: { n: number; title: string; right?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <div className="flex items-baseline justify-between gap-3">
        <span className="tracking-widest uppercase text-[10px] text-foreground/50">
          {n} · {title}
        </span>
        {right && <span className="text-foreground/40 text-right">{right}</span>}
      </div>
      <div className="pl-3 space-y-1">{children}</div>
    </div>
  );
}

/**
 * Debug Mode panel under a concierge reply. Collapsed: one summary line
 * (guardrail outcomes, agent model, tools, tokens). Expanded: the pipeline in
 * the order it ran — 1 guardrails, 2 agent, 3 tools. Model names are shortened,
 * with the full id on hover.
 */
export function ChatDebugPanel({
  debug,
  expanded,
  onToggle,
  size = "sm",
}: {
  debug: DebugInfo;
  expanded: boolean;
  onToggle?: () => void;
  size?: "sm" | "md";
}) {
  const { t } = useLanguage();
  const c = t.concierge;
  const pad = size === "md" ? "px-4" : "px-3";
  const checks: Array<[SafeguardDebug, CheckKind]> = [];
  if (debug.safeguard) checks.push([debug.safeguard, "content"]);
  if (debug.promptInjection) checks.push([debug.promptInjection, "promptInjection"]);

  const agentStrategy = debug.guardrailStrategy === "agent";
  const blockedBefore = !agentStrategy && checks.some(([s]) => s.blocked);
  const tokens = debug.totalTokens >= 1000 ? `${(debug.totalTokens / 1000).toFixed(1)}k` : `${debug.totalTokens}`;
  const cfg = debug.guardrailConfig;
  const shortCfg = cfg
    ? {
        ...cfg,
        decisionModel: shortModelName(cfg.decisionModel),
        llm: shortModelName(cfg.llm),
        contentLlm: cfg.contentLlm ? shortModelName(cfg.contentLlm) : cfg.contentLlm,
        contentModel: shortModelName(cfg.contentModel),
        injectionModel: shortModelName(cfg.injectionModel),
      }
    : null;
  const guardMs = checks.reduce((m, [s]) => Math.max(m, s.latencyMs), 0);   // the checks run in parallel
  const toolMs = debug.toolCalls.reduce((sum, call) => sum + (call.durationMs ?? 0), 0);
  const totalMs = agentStrategy ? debug.agentMs ?? null : guardMs + (debug.agentMs ?? 0);

  return (
    <div className={`border border-white/10 bg-black/30 font-mono ${size === "md" ? "text-xs" : "text-[12px]"}`}>
      {/* 1 · Summary line */}
      <button
        type="button"
        onClick={onToggle}
        className={`w-full flex items-center justify-between gap-3 ${pad} py-1.5 text-foreground/70 hover:text-foreground transition-colors`}
      >
        <span className="flex flex-wrap items-baseline gap-x-3 gap-y-0.5 text-left">
          {checks.map(([s, kind]) => {
            const { mark, tone } = checkMark(s);
            return (
              <span key={kind} className={tone}>
                {mark} {kind === "content" ? c.safeguardLabel : c.injectionGuardLabel}
              </span>
            );
          })}
          {debug.escalation && (
            <span className={escalationMark(debug.escalation).tone}>
              {escalationMark(debug.escalation).mark} {c.escalationLabel}
            </span>
          )}
          <span className="text-foreground/60">
            {blockedBefore ? c.debugAgentNotRun : <Model id={debug.model} />}
            {!blockedBefore && ` · ${c.debugToolCount(debug.toolCalls.length)} · ${tokens} ${c.debugTokensWord}`}
            {totalMs ? ` · ${fmtMs(totalMs)}` : ""}
          </span>
        </span>
        {onToggle && (expanded ? <ChevronUp className="w-3 h-3 shrink-0" /> : <ChevronDown className="w-3 h-3 shrink-0" />)}
      </button>

      {/* 2 · Pipeline, in the order it ran */}
      {expanded && (
        <div className={`${pad} pb-3 pt-2 space-y-3 border-t border-white/10`}>
          {checks.length > 0 && (
            <Step
              n={1}
              title={`${c.debugStepGuardrails}${debug.guardrailStrategy ? ` · ${c.guardrailStrategyName(debug.guardrailStrategy)}` : ""}`}
              right={agentStrategy ? undefined : checks.length > 1 ? (cfg?.sharedRequest ? c.debugShared(fmtMs(guardMs)) : c.debugParallel(fmtMs(guardMs))) : fmtMs(guardMs)}
            >
              {shortCfg && (
                <div className="text-foreground/40">{c.guardrailSetup(shortCfg, shortModelName(debug.model))}</div>
              )}
              {checks.map(([s, kind]) => (
                <CheckRow key={kind} s={s} kind={kind} configModel={cfg?.decisionModel ?? null} />
              ))}
              {debug.escalation && <EscalationRow e={debug.escalation} />}
            </Step>
          )}
          {/* blocked before the agent: no agent / tools steps (the check line says so) */}
          {!blockedBefore && (
            <Step n={checks.length > 0 ? 2 : 1} title={c.debugStepAgent} right={fmtMs(debug.agentMs)}>
              <div className="text-foreground/70">
                <Model id={debug.model} /> · {c.debugTokenSplit(debug.promptTokens, debug.completionTokens)}
              </div>
            </Step>
          )}
          {!blockedBefore && (
            <Step n={checks.length > 0 ? 3 : 2} title={c.debugStepTools} right={toolMs ? fmtMs(toolMs) : undefined}>
              {debug.toolCalls.length === 0 ? (
                <div className="text-foreground/60 italic">{c.noToolCalls}</div>
              ) : (
                debug.toolCalls.map((call, i) => (
                  <div key={i} className="flex items-baseline justify-between gap-3">
                    <span className="text-primary/90">{c.toolTraceLabel(call.tool, call.kind)}</span>
                    {call.durationMs != null && <span className="shrink-0 text-foreground/40 tabular-nums">{fmtMs(call.durationMs)}</span>}
                  </div>
                ))
              )}
            </Step>
          )}
        </div>
      )}
    </div>
  );
}
