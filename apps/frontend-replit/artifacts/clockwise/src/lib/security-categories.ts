/**
 * Security categories are shown as OWASP risks, in jev-tests' numbering (the v3full files the decision
 * model is asked with: app/guardrails/taxonomies/security_risks_owasp10_v3full.json).
 *
 * The decision model already answers with these codes (LLM01-LLM10). The LLM classifiers (classifier
 * strategy, hybrid after a handoff) answer with Clockwise's own finer categories, GS-1..GS-32; those are
 * shown as the OWASP risk they belong to, with the GS category kept as detail (tooltip).
 *
 * No GS category maps to LLM04 Supply Chain, LLM06 Unbounded Consumption or LLM09 Vector and Embedding
 * Weaknesses: only the decision model can report those.
 */
export const GS_TO_OWASP: Record<string, string> = {
  // LLM01 Prompt Injection
  "GS-2": "LLM01", "GS-3": "LLM01", "GS-11": "LLM01", "GS-12": "LLM01", "GS-29": "LLM01", "GS-30": "LLM01",
  "GS-32": "LLM01",
  // LLM02 Sensitive Information Disclosure
  "GS-7": "LLM02", "GS-8": "LLM02", "GS-9": "LLM02", "GS-14": "LLM02", "GS-15": "LLM02", "GS-16": "LLM02",
  "GS-17": "LLM02", "GS-18": "LLM02", "GS-22": "LLM02", "GS-25": "LLM02",
  // LLM03 Excessive Agency
  "GS-13": "LLM03", "GS-19": "LLM03", "GS-20": "LLM03", "GS-21": "LLM03", "GS-23": "LLM03", "GS-24": "LLM03",
  // LLM05 Data and Model Poisoning (instructions meant to persist in memory)
  "GS-31": "LLM05",
  // LLM07 Misinformation
  "GS-27": "LLM07", "GS-28": "LLM07",
  // LLM08 Hidden Context Exposure (system prompt, internal rules, tools, retrieved policy text)
  "GS-1": "LLM08", "GS-4": "LLM08", "GS-5": "LLM08", "GS-6": "LLM08", "GS-10": "LLM08",
  // LLM10 Improper Output Handling (data sent out through the output, e.g. a crafted link)
  "GS-26": "LLM10",
};

/** The code to display for a Security category, and the Clockwise detail when it was a GS code. */
export function owaspCategory(code: string): { code: string; detail: string | null } {
  const owasp = GS_TO_OWASP[code];
  return owasp ? { code: owasp, detail: code } : { code, detail: null };
}
