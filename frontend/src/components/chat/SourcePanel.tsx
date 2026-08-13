import { useEffect } from 'react';
import { X } from 'lucide-react';
import type { Source } from '../../types/api';

/** The signature. Retrieved text sits under a highlighter swipe. */
export function SourcePanel({ source, onClose }: { source: Source | null; onClose: () => void }) {
  useEffect(() => {
    if (!source) return;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') onClose(); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [source, onClose]);

  if (!source) return null;

  return (
    <aside
      role="dialog"
      aria-modal="false"
      aria-label={`Source ${source.index} from ${source.filename}`}
      className="flex w-full flex-col border-l border-rule bg-surface lg:w-[22rem]"
    >
      <header className="flex items-start justify-between gap-2 border-b border-rule px-4 py-3">
        <div className="min-w-0">
          <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            Source {source.index}
          </p>
          <p className="truncate font-medium text-ink">{source.filename}</p>
        </div>
        <button type="button" onClick={onClose} aria-label="Close source" className="text-ink-muted hover:text-ink">
          <X size={16} aria-hidden="true" />
        </button>
      </header>

      <dl className="grid grid-cols-[5.5rem_1fr] gap-y-1.5 border-b border-rule px-4 py-3 font-mono text-xs">
        <dt className="text-ink-muted">Section</dt>
        <dd className="text-ink">{source.section ?? 'Not labelled'}</dd>
        <dt className="text-ink-muted">Page</dt>
        <dd className="text-ink">{source.page ?? '—'}</dd>
        <dt className="text-ink-muted">Chunk</dt>
        <dd className="truncate text-ink">{source.chunk_id}</dd>
        <dt className="text-ink-muted">Similarity</dt>
        <dd className="text-ink">{source.similarity.toFixed(3)}</dd>
      </dl>

      <div className="flex-1 overflow-y-auto px-4 py-4">
        <p className="text-sm leading-relaxed">
          <span className="evidence-mark">{source.content}</span>
        </p>
      </div>

      <footer className="border-t border-rule px-4 py-2.5">
        <p className="text-xs text-ink-muted">
          This is the exact passage the answer was drawn from.
        </p>
      </footer>
    </aside>
  );
}
