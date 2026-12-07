import { useLanguage } from "@/lib/i18n/context";

/**
 * Showcase usage limits under the chat input: messages left today, and a
 * character counter once the message gets close to the maximum length.
 * Nothing is shown for an unlimited visitor (the owner's key).
 */
export function ChatQuotaLine({
  messagesLeft,
  messageLimit,
  unlimited,
  outOfMessages,
  inputLength,
  maxMessageChars,
  className = "",
}: {
  messagesLeft: number | null;
  messageLimit: number | null;
  unlimited: boolean;
  outOfMessages: boolean;
  inputLength: number;
  maxMessageChars: number;
  className?: string;
}) {
  const { t } = useLanguage();
  const c = t.concierge;
  const nearMax = inputLength >= Math.floor(maxMessageChars * 0.8);
  if (unlimited && !nearMax) return null;

  return (
    <div className={`flex justify-between gap-3 text-[11px] tracking-wide ${className}`}>
      <span className={outOfMessages ? "text-amber-400" : "text-muted-foreground/50"}>
        {!unlimited && messagesLeft !== null && messageLimit !== null
          ? outOfMessages
            ? c.quotaReached
            : c.quotaLeft(messagesLeft, messageLimit)
          : ""}
      </span>
      {nearMax && (
        <span className={inputLength >= maxMessageChars ? "text-amber-400" : "text-muted-foreground/50"}>
          {inputLength} / {maxMessageChars}
        </span>
      )}
    </div>
  );
}
