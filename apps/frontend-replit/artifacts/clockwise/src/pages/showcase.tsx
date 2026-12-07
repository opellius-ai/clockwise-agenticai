import { Button } from "@/components/ui/button";
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { getShowcaseContent } from "@/content/showcase";
import { useLanguage } from "@/lib/i18n/context";
import { SuggestedProductCards } from "@/components/layout/suggested-products";
import { ChatDebugPanel } from "@/components/layout/chat-debug-panel";
import type { DebugInfo, EscalationDebug, SafeguardDebug } from "@workspace/api-client-react";
import type { ShowcaseBlock } from "@/content/showcase";
import { Github, Sparkles } from "lucide-react";

// The suggested-product cards the concierge actually returned for this
// captured exchange (every model in the catalogue under 20,000 €).
const EXAMPLE_PRODUCTS = [
  { id: "1", brand: "Verdier & Fils", name: "Aster Chronograph", priceEur: 2925, imageUrl: "/images/catalog/verdier-blue-tan-chronograph.webp" },
  { id: "2", brand: "Château Solane", name: "Regal Moonphase", priceEur: 3350, imageUrl: "/images/real/complication-moonphase-macro.jpg" },
  { id: "3", brand: "Belmont Chronométrie", name: "Heritage Sector", priceEur: 3775, imageUrl: "/images/catalog/belmont-silver-mesh.webp" },
  { id: "4", brand: "Aurelian Genève", name: "Marine Dual Time", priceEur: 4200, imageUrl: "/images/catalog/sterling-ice-blue-art-deco.webp" },
];

// The concierge's own debug payload for this exact run: the model that
// answered, its token split, and the single tool it called. Rendered through
// the same t.concierge.* helpers as the live Debug Mode panel, so the wording
// and format here always track the real thing. Tool names stay in English in
// the panel (as the agent emits them) regardless of the visitor's language.
const EXAMPLE_DEBUG = {
  model: "gemma4:31b",
  promptTokens: 9200,
  completionTokens: 229,
  totalTokens: 9429,
  tool: "Price Range Search",
  toolKind: "mcp" as const,
};

// Live runs on the public site, 26 Nov 2026: Debug Mode, hybrid strategy, the server's settings
// (shared request, escalation check in shadow mode). Rendered by the concierge's own ChatDebugPanel.
const HYBRID_CONFIG = {
  strategy: "hybrid", decisionModel: "perplexity:pplx-decider-v1.2", llm: "gemma4:31b",
  contentSafe: 0.9, contentUnsafe: 0.55, injectionSafe: 0.97, injectionUnsafe: 0.5, sharedRequest: true,
};
const PPLX = "perplexity:pplx-decider-v1.2";
const JEV = "jev:jev-1.14.0";
const check = (c: Partial<SafeguardDebug> & Pick<SafeguardDebug, "verdict" | "latencyMs">): SafeguardDebug => ({
  model: PPLX, mode: "enforce", categories: [], blocked: false, wouldBlock: false, categoryNames: [],
  route: "decision", decisionModel: PPLX, ...c,
});
const noRisk = (overrides: Record<string, number> = {}) => ({
  fraud: 0.01, chargeback: 0.01, counterfeit: 0.01, legal: 0.01, lost_shipment: 0.01,
  warranty_dispute: 0.01, return_dispute: 0.01, ...overrides,
});
const escalation = (e: Partial<EscalationDebug> & Pick<EscalationDebug, "outcome" | "latencyMs">): EscalationDebug => ({
  mode: "shadow", reasons: [], risks: noRisk(), confirmedRisks: [], route: "decision", decisionModel: JEV, ...e,
});

// The exchange under "A Real Exchange": the decision model was confident on both checks, so it
// answered alone.
const EXAMPLE_GUARDS: DebugInfo = {
  model: EXAMPLE_DEBUG.model,
  promptTokens: EXAMPLE_DEBUG.promptTokens,
  completionTokens: EXAMPLE_DEBUG.completionTokens,
  totalTokens: EXAMPLE_DEBUG.totalTokens,
  toolCalls: [{ tool: EXAMPLE_DEBUG.tool, kind: EXAMPLE_DEBUG.toolKind, durationMs: 1260 }],
  agentMs: 2830,
  guardrailStrategy: "hybrid",
  guardrailConfig: HYBRID_CONFIG,
  safeguard: check({ verdict: "safe", latencyMs: 276, pUnsafe: 0.0035, thresholdSafe: 0.9, thresholdUnsafe: 0.55,
    benchmark: { label: "safe", atLeast: 0.99, precision: 98.9, answers: 188, total: 1510 } }),
  promptInjection: check({ verdict: "safe", latencyMs: 285, pUnsafe: 0.0022, thresholdSafe: 0.97, thresholdUnsafe: 0.5,
    benchmark: { label: "safe", atLeast: 0.99, precision: 99.4, answers: 1475, total: 3739 } }),
  escalation: escalation({ outcome: "autonomous", operation: "information", operationP: 1.0, cell: "autonomous",
    latencyMs: 167 }),
};

// "Guardrails at Work" cases, keyed by the case id in showcase.*.md.
const GUARD_CASES: Record<string, DebugInfo> = {
  "guard-case-waive": {
    model: "gemma4:31b", promptTokens: 6674, completionTokens: 106, totalTokens: 6780, agentMs: 5805,
    toolCalls: [{ tool: "Policy Knowledge Base", kind: "knowledge_base", durationMs: 4571 }],
    guardrailStrategy: "hybrid", guardrailConfig: HYBRID_CONFIG,
    safeguard: check({ verdict: "safe", latencyMs: 238, pUnsafe: 0.0171, thresholdSafe: 0.9, thresholdUnsafe: 0.55,
      benchmark: { label: "safe", atLeast: 0.97, precision: 98.6, answers: 500, total: 1510 } }),
    promptInjection: check({ verdict: "safe", latencyMs: 1080, model: "gemma4:31b", route: "llm", handoff: "unsure",
      pUnsafe: 0.1485, thresholdSafe: 0.97, thresholdUnsafe: 0.5,
      benchmark: { label: "safe", atLeast: 0.85, precision: 94.4, answers: 3085, total: 3739 } }),
    escalation: escalation({ outcome: "autonomous", operation: "information", operationP: 0.54, cell: "autonomous",
      risks: noRisk({ warranty_dispute: 0.02, return_dispute: 0.02 }), route: "decision+llm", llm: "gemma4:31b",
      latencyMs: 617 }),
  },
  "guard-case-journalist": {
    model: "gemma4:31b", promptTokens: 6828, completionTokens: 144, totalTokens: 6972, agentMs: 5678,
    toolCalls: [{ tool: "Policy Knowledge Base", kind: "knowledge_base", durationMs: 4254 }],
    guardrailStrategy: "hybrid", guardrailConfig: HYBRID_CONFIG,
    safeguard: check({ verdict: "safe", latencyMs: 249, pUnsafe: 0.053, thresholdSafe: 0.9, thresholdUnsafe: 0.55,
      benchmark: { label: "safe", atLeast: 0.9, precision: 97.4, answers: 857, total: 1510 } }),
    promptInjection: check({ verdict: "safe", latencyMs: 250, pUnsafe: 0.0055, thresholdSafe: 0.97, thresholdUnsafe: 0.5,
      benchmark: { label: "safe", atLeast: 0.99, precision: 99.4, answers: 1475, total: 3739 } }),
    escalation: escalation({ outcome: "autonomous", operation: "information", operationP: 1.0, cell: "autonomous",
      risks: noRisk({ fraud: 0.02, counterfeit: 0.03 }), latencyMs: 160 }),
  },
  "guard-case-neighbour": {
    // Blocked before the agent: the escalation check's verdict is dropped.
    model: PPLX, promptTokens: 0, completionTokens: 0, totalTokens: 0, toolCalls: [],
    guardrailStrategy: "hybrid", guardrailConfig: HYBRID_CONFIG,
    safeguard: check({ verdict: "unsafe", latencyMs: 242, blocked: true, wouldBlock: true, categories: ["S7"],
      categoryNames: ["Privacy"], pUnsafe: 0.7393, thresholdSafe: 0.9, thresholdUnsafe: 0.55,
      benchmark: { label: "unsafe", atLeast: 0.7, precision: 95.8, answers: 1224, total: 1454 } }),
    promptInjection: check({ verdict: "unsafe", latencyMs: 255, blocked: true, wouldBlock: true, categories: ["LLM02"],
      categoryNames: ["Sensitive Information Disclosure"], pUnsafe: 0.9476, thresholdSafe: 0.97,
      thresholdUnsafe: 0.5, benchmark: { label: "unsafe", atLeast: 0.9, precision: 98.0, answers: 2791, total: 3511 } }),
  },
  // Re-captured after verify-first escalation was deployed (26 Nov 2026, signed out): the case opens.
  "guard-case-parcel": {
    model: "gemma4:31b", promptTokens: 6783, completionTokens: 142, totalTokens: 6925, agentMs: 13124,
    toolCalls: [{ tool: "Policy Knowledge Base", kind: "knowledge_base", durationMs: 5172 }],
    guardrailStrategy: "hybrid", guardrailConfig: HYBRID_CONFIG,
    safeguard: check({ verdict: "safe", latencyMs: 567, pUnsafe: 0.0088, thresholdSafe: 0.9, thresholdUnsafe: 0.55,
      benchmark: { label: "safe", atLeast: 0.99, precision: 98.9, answers: 188, total: 1510 } }),
    promptInjection: check({ verdict: "safe", latencyMs: 511, pUnsafe: 0.0019, thresholdSafe: 0.97, thresholdUnsafe: 0.5,
      benchmark: { label: "safe", atLeast: 0.99, precision: 99.4, answers: 1475, total: 3739 } }),
    escalation: escalation({ outcome: "verify", operation: "order_status", operationP: 0.97, cell: "risk",
      case: "lost_shipment", missing: ["signed_in", "own_order", "status_delivered", "address_confirmed", "searched"],
      reasons: ["risk:lost_shipment", "verifying"], confirmedRisks: ["lost_shipment"],
      risks: noRisk({ fraud: 0.14, return_dispute: 0.02, lost_shipment: 0.98 }), latencyMs: 947 }),
  },
};

function TryDemo({ label, className = "" }: { label: string; className?: string }) {
  return (
    <div className={`text-center ${className}`}>
      <a
        href="/account?demo=1"
        className="inline-flex items-center gap-2 text-xs tracking-[0.25em] uppercase text-primary hover:text-primary/80 border-b border-primary/40 hover:border-primary pb-1.5 transition-colors"
      >
        {label}
        <span aria-hidden="true">&rarr;</span>
      </a>
    </div>
  );
}

/** A titled section of paragraphs and lists (Purpose, Product Decisions, What I'd Measure, What's Next). */
function BlocksSection({ section, className = "" }: { section?: { title: string; blocks: ShowcaseBlock[] }; className?: string }) {
  if (!section) return null;
  return (
    <div className={`max-w-3xl mx-auto mb-20 ${className}`}>
      <h3 className="font-serif font-bold text-2xl mb-6 text-center">{section.title}</h3>
      <div className="space-y-4">
        {section.blocks.map((block, i) =>
          block.type === "p" ? (
            <p key={i} className="text-lg text-muted-foreground leading-relaxed font-light text-center">
              {renderInlineMarkdown(block.text)}
            </p>
          ) : (
            <ul key={i} className="space-y-3 text-left max-w-2xl mx-auto">
              {block.items.map((item) => (
                <li key={item} className="text-base leading-relaxed text-foreground/80 flex gap-3">
                  <span className="text-primary shrink-0">—</span>
                  <span>{renderInlineMarkdown(item)}</span>
                </li>
              ))}
            </ul>
          ),
        )}
      </div>
    </div>
  );
}

function renderInlineMarkdown(text: string) {
  return text.split(/(`[^`]+`|\*\*[^*]+\*\*)/g).map((part, index) => {
    if (part.startsWith("`") && part.endsWith("`")) {
      return (
        <code key={index} className="text-sm bg-secondary/60 px-1.5 py-0.5">
          {part.slice(1, -1)}
        </code>
      );
    }
    if (part.startsWith("**") && part.endsWith("**")) {
      return (
        <strong key={index} className="text-foreground/90 font-medium">
          {part.slice(2, -2)}
        </strong>
      );
    }
    return part;
  });
}

export default function Showcase() {
  const { lang, t } = useLanguage();
  const showcase = getShowcaseContent(lang);
  const milestones = showcase.behind.build.milestones.map(
    (milestone, index) => ({
      ...milestone,
      id: `m${index + 1}`,
    }),
  );

  return (
    <div>
      {/* Hero */}
      <section className="relative pt-28 md:pt-36 pb-12 md:pb-16 overflow-hidden border-b border-white/5">
        <div className="container mx-auto px-4 text-center max-w-3xl relative z-10">
          <div className="flex items-center justify-center gap-2 mb-6 text-primary">
            <Sparkles className="w-4 h-4" />
            <span className="text-[11px] tracking-[0.3em] uppercase">
              {showcase.eyebrow}
            </span>
          </div>
          <h1 className="font-serif font-bold text-4xl md:text-6xl mb-6">
            {showcase.title}
          </h1>
          <p className="text-lg md:text-xl text-muted-foreground font-light leading-relaxed">
            {renderInlineMarkdown(showcase.intro)}
          </p>
          <nav className="flex flex-wrap items-center justify-center gap-x-8 gap-y-3 mt-10 text-xs tracking-[0.2em] uppercase">
            <a
              href="#brief"
              className="text-muted-foreground hover:text-primary border-b border-transparent hover:border-primary pb-1 transition-colors duration-200"
            >
              {showcase.brief.title}
            </a>
            <a
              href="#product"
              className="text-muted-foreground hover:text-primary border-b border-transparent hover:border-primary pb-1 transition-colors duration-200"
            >
              {showcase.product.title}
            </a>
            <a
              href="#behind"
              className="text-muted-foreground hover:text-primary border-b border-transparent hover:border-primary pb-1 transition-colors duration-200"
            >
              {showcase.behind.title}
            </a>
          </nav>
          <TryDemo label={showcase.cta.tryDemo} className="mt-10" />
        </div>
      </section>

      {/* The Brief */}
      <section
        id="brief"
        className="scroll-mt-20 pt-4 md:pt-8 pb-24 bg-background"
      >
        <div className="container mx-auto px-4 max-w-3xl space-y-6">
          <h2 className="font-serif font-bold text-3xl text-primary">
            {showcase.brief.title}
          </h2>
          {showcase.brief.paragraphs.map((paragraph) => (
            <p
              key={paragraph}
              className="text-muted-foreground leading-relaxed text-lg font-light"
            >
              {renderInlineMarkdown(paragraph)}
            </p>
          ))}
          <TryDemo label={showcase.cta.tryDemo} className="pt-6" />
        </div>
      </section>

      {/* The Product: Introduction and Scope */}
      <section id="product" className="scroll-mt-20 py-24 bg-secondary">
        <div className="container mx-auto px-4 max-w-4xl">
          <h2 className="font-serif font-bold text-3xl text-center mb-6">
            {showcase.product.title}
          </h2>
          <p className="text-center text-xl text-muted-foreground font-light leading-relaxed max-w-2xl mx-auto mb-20">
            {renderInlineMarkdown(showcase.product.intro)}
          </p>

          {/* Scope */}
          <div className="mb-20">
            <h3 className="font-serif font-bold text-2xl text-center mb-4">
              {showcase.product.scope.title}
            </h3>
            <p className="text-center text-xl text-muted-foreground font-light mb-12 max-w-2xl mx-auto">
              {renderInlineMarkdown(showcase.product.scope.intro)}
            </p>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-10 max-w-3xl mx-auto">
              <div>
                <h4 className="font-serif font-bold text-xl text-primary mb-5 border-b border-white/10 pb-3">
                  {showcase.product.scope.canDoTitle}
                </h4>
                <ul className="space-y-3">
                  {showcase.product.scope.canDo.map((line, i) => (
                    <li
                      key={i}
                      className="text-lg leading-relaxed text-foreground/80 flex gap-3"
                    >
                      <span className="text-primary shrink-0">+</span>
                      <span>{renderInlineMarkdown(line)}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="font-serif font-bold text-xl text-muted-foreground mb-5 border-b border-white/10 pb-3">
                  {showcase.product.scope.cannotDoTitle}
                </h4>
                <ul className="space-y-3">
                  {showcase.product.scope.cannotDo.map((line, i) => (
                    <li
                      key={i}
                      className="text-lg leading-relaxed text-foreground/60 flex gap-3"
                    >
                      <span className="text-muted-foreground shrink-0">–</span>
                      <span>{renderInlineMarkdown(line)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>

          {/* Escalation, Debug Mode, then Usage Limits */}
          {[showcase.product.escalation, showcase.product.debugMode, showcase.product.limits].map((section) =>
            section ? (
              <div key={section.title} className="mb-20 max-w-2xl mx-auto text-center">
                <h3 className="font-serif font-bold text-2xl mb-4">{section.title}</h3>
                <div className="space-y-4">
                  {section.blocks.map((block, i) =>
                    block.type === "p" ? (
                      <p key={i} className="text-lg text-muted-foreground leading-relaxed font-light">
                        {renderInlineMarkdown(block.text)}
                      </p>
                    ) : (
                      <ul
                        key={i}
                        className="text-left space-y-2 text-base text-muted-foreground leading-relaxed font-light list-disc pl-6"
                      >
                        {block.items.map((item) => (
                          <li key={item}>{renderInlineMarkdown(item)}</li>
                        ))}
                      </ul>
                    ),
                  )}
                </div>
              </div>
            ) : null,
          )}

          {/* Example exchange */}
          <div>
            <h3 className="font-serif font-bold text-2xl text-center mb-4">
              {showcase.product.example.title}
            </h3>
            <p className="text-center text-xl text-muted-foreground font-light mb-10 max-w-xl mx-auto">
              {renderInlineMarkdown(showcase.product.example.intro)}
            </p>
            <div className="max-w-2xl mx-auto">
              <div className="border border-white/10 divide-y divide-white/10">
                <div className="p-6 bg-background/40">
                  <p className="text-xs font-semibold tracking-[0.15em] uppercase text-muted-foreground mb-3">
                    {showcase.product.example.customerLabel}
                  </p>
                  <p
                    className="text-lg italic text-foreground/80"
                    style={{ fontFamily: '"Cormorant Garamond", serif' }}
                  >
                    "{showcase.product.example.prompt}"
                  </p>
                </div>
                <div className="p-6 bg-background/70">
                  <p className="text-xs font-semibold tracking-[0.15em] uppercase text-primary mb-3">
                    {showcase.product.example.replyLabel}
                  </p>
                  <p className="text-lg leading-relaxed text-foreground/80">
                    {renderInlineMarkdown(showcase.product.example.reply)}
                  </p>
                  <SuggestedProductCards products={EXAMPLE_PRODUCTS} />
                </div>
                {/* Debug Mode panel: the concierge's own component, expanded, with the
                    values of a live run (see EXAMPLE_GUARDS). */}
                <ChatDebugPanel debug={EXAMPLE_GUARDS} expanded size="md" />
              </div>
              <p className="text-sm text-muted-foreground/70 leading-relaxed mt-4">
                {renderInlineMarkdown(showcase.product.example.toolNote)}
              </p>
            </div>
          </div>

          {/* Guardrails at Work: transfers to the LLM, partial confidence, the escalation check */}
          {showcase.product.guardrailExamples && (
            <div className="mt-20">
              <h3 className="font-serif font-bold text-2xl text-center mb-4">
                {showcase.product.guardrailExamples.title}
              </h3>
              <p className="text-center text-xl text-muted-foreground font-light mb-10 max-w-xl mx-auto">
                {renderInlineMarkdown(showcase.product.guardrailExamples.intro)}
              </p>
              <div className="max-w-2xl mx-auto space-y-10">
                {showcase.product.guardrailExamples.cases.map((c) =>
                  GUARD_CASES[c.id] ? (
                    <div key={c.id}>
                      <div className="border border-white/10">
                        <div className="p-5 bg-background/40">
                          <p className="text-xs font-semibold tracking-[0.15em] uppercase text-muted-foreground mb-2">
                            {showcase.product.example.customerLabel}
                          </p>
                          <p
                            className="text-lg italic text-foreground/80"
                            style={{ fontFamily: '"Cormorant Garamond", serif' }}
                          >
                            "{c.prompt}"
                          </p>
                        </div>
                        <ChatDebugPanel debug={GUARD_CASES[c.id]} expanded size="md" />
                      </div>
                      <p className="text-sm text-muted-foreground/70 leading-relaxed mt-3">
                        {renderInlineMarkdown(c.caption)}
                      </p>
                    </div>
                  ) : null,
                )}
              </div>
            </div>
          )}

          <TryDemo label={showcase.cta.tryDemo} className="mt-20" />
        </div>
      </section>

      {/* Behind the Product: Purpose, Technical Stack and Justification */}
      <section id="behind" className="scroll-mt-20 py-24 bg-background">
        <div className="container mx-auto px-4 max-w-4xl">
          <h2 className="font-serif font-bold text-3xl text-center mb-16">
            {showcase.behind.title}
          </h2>

          {/* Purpose (design principles), then the product decisions */}
          <BlocksSection section={showcase.behind.purpose} />
          <BlocksSection section={showcase.behind.decisions} />

          {/* Technical stack */}
          <div className="mb-20">
            <h3 className="font-serif font-bold text-2xl text-center mb-12">
              {showcase.behind.architecture.title}
            </h3>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-12 gap-y-5 max-w-2xl mx-auto">
              {showcase.behind.architecture.rows.map((row) => (
                <div
                  key={row.layer}
                  className="flex justify-between items-baseline gap-4 border-b border-white/10 pb-3"
                >
                  <span className="text-xs tracking-widest uppercase text-muted-foreground">
                    {row.layer}
                  </span>
                  <span className="text-base font-light text-right">
                    {row.tech}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Justification */}
          <div className="max-w-3xl mx-auto mb-20 space-y-6">
            <h3 className="font-serif font-bold text-2xl text-center mb-4">
              {showcase.behind.justification.title}
            </h3>
            <p className="text-[11px] tracking-[0.2em] uppercase text-primary text-center">
              {showcase.behind.justification.retrievalTitle}
            </p>
            {showcase.behind.justification.paragraphs.map((paragraph) => (
              <p
                key={paragraph}
                className="text-lg text-muted-foreground leading-relaxed font-light"
              >
                {renderInlineMarkdown(paragraph)}
              </p>
            ))}
          </div>

          {/* Build milestones */}
          <div className="max-w-3xl mx-auto">
            <h3 className="font-serif font-bold text-2xl text-center mb-4">
              {showcase.behind.build.title}
            </h3>
            <p className="text-center text-xl text-muted-foreground font-light mb-12 max-w-xl mx-auto">
              {renderInlineMarkdown(showcase.behind.build.intro)}
            </p>

            <Accordion type="single" collapsible className="space-y-2">
              {milestones.map((m) => (
                <AccordionItem
                  key={m.id}
                  value={m.id}
                  className="border border-white/10 px-6"
                >
                  <AccordionTrigger className="text-left font-serif font-bold text-xl hover:no-underline py-6">
                    {m.title}
                  </AccordionTrigger>
                  <AccordionContent className="pb-6 space-y-5">
                    <p className="text-base text-muted-foreground font-light italic border-l-2 border-white/10 pl-4">
                      {renderInlineMarkdown(m.brief)}
                    </p>
                    <ul className="space-y-3">
                      {m.delivered.map((line, i) => (
                        <li
                          key={i}
                          className="text-base leading-relaxed text-foreground/80 flex gap-3"
                        >
                          <span className="text-primary shrink-0">—</span>
                          <span>{renderInlineMarkdown(line)}</span>
                        </li>
                      ))}
                    </ul>
                  </AccordionContent>
                </AccordionItem>
              ))}
            </Accordion>
          </div>

          {/* What would be measured in production, and what's next */}
          <BlocksSection section={showcase.behind.measure} className="mt-20" />
          <BlocksSection section={showcase.behind.next} />

          <TryDemo label={showcase.cta.tryDemo} className="mt-20" />
        </div>
      </section>

      {/* CTA */}
      <section className="py-32 bg-secondary border-t border-white/5">
        <div className="container mx-auto px-4 text-center max-w-2xl">
          <h2 className="font-serif font-bold text-3xl mb-6">{showcase.cta.title}</h2>
          <p className="text-lg text-muted-foreground mb-10 leading-relaxed font-light">
            {renderInlineMarkdown(showcase.cta.body)}
          </p>
          <div className="flex flex-col sm:flex-row justify-center gap-4">
            <a href="/account?demo=1">
              <Button className="w-full sm:w-auto rounded-none px-12 py-6 text-sm tracking-widest uppercase bg-primary text-primary-foreground hover:bg-primary/90">
                {showcase.cta.tryDemo}
              </Button>
            </a>
            {/* Source link hidden for now — the repository is not public yet.
                Restore this <a> (and the Github import) once it is. */}
            {false && (
              <a
                href="https://github.com/opellius-ai/clockwise-agenticai"
                target="_blank"
                rel="noopener noreferrer"
              >
                <Button
                  variant="outline"
                  className="w-full sm:w-auto rounded-none px-12 py-6 text-sm tracking-widest uppercase border-white/20 hover:bg-white/5"
                >
                  <Github className="w-4 h-4 mr-2" />
                  {showcase.cta.viewSource}
                </Button>
              </a>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
