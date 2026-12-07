import { ShieldAlert } from "lucide-react";
import { useLanguage } from "@/lib/i18n/context";

/**
 * Debug mode only: test prompts for the guardrails (Safety, Security,
 * borderline), shown under the usual suggestions and styled apart from them.
 */
export function DebugPrompts({
  prompts,
  onSend,
  size = "sm",
}: {
  prompts: string[];
  onSend: (prompt: string) => void;
  size?: "sm" | "lg";
}) {
  const { t } = useLanguage();
  const c = t.concierge;
  if (prompts.length === 0) return null;
  const text = size === "lg" ? "text-xs px-4 py-2" : "text-[13px] px-3 py-1.5";
  return (
    <div className="space-y-2 pt-1">
      <div
        className="flex items-center gap-1.5 text-[10px] tracking-[0.25em] uppercase text-red-400/70"
        title={c.debugPromptsHint}
      >
        <ShieldAlert className="w-3 h-3" />
        {c.debugPromptsLabel}
      </div>
      <div className={size === "lg" ? "flex flex-wrap gap-3" : "flex flex-col items-start gap-2"}>
        {prompts.map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => onSend(prompt)}
            className={`text-left leading-snug text-red-300/70 hover:text-red-300 border border-red-400/20 hover:border-red-400/50 rounded-sm transition-colors ${text}`}
          >
            {prompt}
          </button>
        ))}
      </div>
    </div>
  );
}
