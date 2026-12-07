/**
 * Short display names for model ids in the debug panel; the full id stays
 * available as a tooltip. Unknown ids are shown as they are.
 */
const NAMES: Array<[RegExp, string]> = [
  [/llama-?guard-?3/i, "Llama Guard 3"],
  [/pplx-decider-flash-v1\.2/i, "Perplexity Decider Flash"],
  [/pplx-decider-v1\.2/i, "Perplexity Decider"],
  [/glide/i, "GLiDE"],
  [/jev-1\.14/i, "Jev 1.14"],
  [/gpt-6-luna/i, "GPT-6 Luna Decisions"],
  [/blatent-struct/i, "Blatent Struct"],
  [/claude-haiku-5-5/i, "Claude Haiku 5.5"],
  [/claude-sonnet-5-5/i, "Claude Sonnet 5.5"],
  [/claude-opus-5-5/i, "Claude Opus 5.5"],
  [/gemma4:31b/i, "Gemma 4 31B"],
  [/mistral-large-4/i, "Mistral Large 4"],
  [/mistral-large-3/i, "Mistral Large 3"],
  [/gpt-oss:120b/i, "GPT-OSS 120B"],
  [/gpt-oss:20b/i, "GPT-OSS 20B"],
  [/deepseek-v4\.1-flash/i, "DeepSeek V4.1 Flash"],
  [/glm-5\.3-flash/i, "GLM 5.3 Flash"],
  [/kimi-k3/i, "Kimi K3"],
];

/** "perplexity:pplx-decider-v1.2 (backup)" -> "Perplexity Decider (backup)". */
export function shortModelName(id: string | null | undefined): string {
  if (!id) return "";
  const backup = /\s*\(backup\)\s*$/i.test(id);
  const bare = id.replace(/\s*\(backup\)\s*$/i, "");
  const hit = NAMES.find(([re]) => re.test(bare));
  const name = hit ? hit[1] : bare;
  return backup ? `${name} (backup)` : name;
}
