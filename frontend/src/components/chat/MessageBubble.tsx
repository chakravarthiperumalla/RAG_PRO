import { AnswerText } from './AnswerText';
import type { Source } from '../../types/api';

export interface DisplayMessage {
  id: number | string;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[] | null;
}

/** One turn of the conversation. User turns are a soft bubble; assistant turns
 * are unstyled prose whose claims are backed by a row of citation buttons. */
export function MessageBubble({
  message, onCite,
}: {
  message: DisplayMessage;
  onCite: (source: Source) => void;
}) {
  if (message.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-[var(--radius-lg)] bg-pen-soft px-4 py-2.5 text-ink">
          <p className="whitespace-pre-wrap text-[15px] leading-relaxed">{message.content}</p>
        </div>
      </div>
    );
  }

  const sources = message.sources ?? [];

  return (
    <div className="flex flex-col gap-2.5">
      <AnswerText answer={message.content} sources={sources} onCite={onCite} />

      {sources.length > 0 ? (
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            Sources
          </span>
          {sources.map((source) => (
            <button
              key={source.index}
              type="button"
              onClick={() => onCite(source)}
              className="rounded-[3px] border border-rule px-1.5 py-0.5 font-mono text-xs text-ink-muted hover:border-pen hover:text-pen"
            >
              [{source.index}] {source.filename}
              {source.section ? ` — ${source.section}` : ''}
            </button>
          ))}
        </div>
      ) : (
        <p className="text-sm text-gap">
          No matching passages — this answer is not drawn from your documents.
        </p>
      )}
    </div>
  );
}
