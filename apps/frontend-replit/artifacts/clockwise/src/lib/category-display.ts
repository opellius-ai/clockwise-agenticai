import type { SafeguardDebug } from "@workspace/api-client-react";
import type { Dict } from "@/lib/i18n/en";
import { owaspCategory } from "@/lib/security-categories";

export type CategoryItem = { text: string; title?: string };

/**
 * The categories of one check, as shown: Safety S1-S14 with their translated names; Security as OWASP
 * risks (LLM01-LLM10), a Clockwise GS category being shown as its OWASP risk with the GS detail as a
 * tooltip. Names: the site's language first, then the name the server sent.
 */
export function categoryItems(s: SafeguardDebug, kind: "content" | "promptInjection", c: Dict["concierge"]): CategoryItem[] {
  const items: CategoryItem[] = [];
  s.categories.forEach((code, i) => {
    if (kind === "content") {
      items.push({ text: `${code} ${c.safeguardCategory(code) || s.categoryNames?.[i] || ""}`.trim() });
      return;
    }
    const { code: owasp, detail } = owaspCategory(code);
    const text = `${owasp} ${c.securityCategory(owasp) || (detail ? "" : s.categoryNames?.[i] ?? "")}`.trim();
    const title = detail ? `${detail} ${c.securityCategory(detail) || s.categoryNames?.[i] || ""}`.trim() : undefined;
    if (!items.some((x) => x.text === text)) items.push({ text, title });
  });
  return items;
}
