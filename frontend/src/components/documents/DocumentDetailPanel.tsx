import { useEffect, useState } from 'react';
import { X } from 'lucide-react';
import { Skeleton } from '../ui/Skeleton';
import { documentService } from '../../services/documents';
import { extractApiError } from '../../services/api';
import { DOCUMENT_TYPE_LABELS, type DocumentDetail } from '../../types/api';

export function DocumentDetailPanel({
  documentId, onClose,
}: {
  documentId: number | null;
  onClose: () => void;
}) {
  const [detail, setDetail] = useState<DocumentDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (documentId === null) return;
    let cancelled = false;
    setDetail(null);
    setError('');
    setLoading(true);
    documentService
      .get(documentId)
      .then((data) => {
        if (!cancelled) setDetail(data);
      })
      .catch((caught) => {
        if (!cancelled) setError(extractApiError(caught));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  useEffect(() => {
    if (documentId === null) return;
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') onClose();
    }
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [documentId, onClose]);

  if (documentId === null) return null;

  return (
    <>
      <div className="fixed inset-0 z-40 bg-black/30" onClick={onClose} aria-hidden="true" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={detail ? detail.filename : 'Document detail'}
        className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-rule bg-surface shadow-[var(--shadow-panel)]"
      >
        <header className="flex items-center justify-between gap-3 border-b border-rule px-4 py-3">
          <div className="min-w-0">
            <h2 className="truncate font-medium text-ink">{detail ? detail.filename : 'Loading…'}</h2>
            {detail && (
              <p className="font-mono text-xs text-ink-muted">
                {DOCUMENT_TYPE_LABELS[detail.document_type]} · {detail.chunk_count} chunks
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="shrink-0 text-ink-muted hover:text-ink"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </header>

        <div className="flex-1 overflow-y-auto px-4 py-4">
          {loading && (
            <div className="flex flex-col gap-3">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          )}

          {!loading && error && <p className="text-sm text-gap">{error}</p>}

          {!loading && !error && detail && detail.chunks.length === 0 && (
            <p className="text-sm text-ink-muted">No chunks to show.</p>
          )}

          {!loading && !error && detail && detail.chunks.length > 0 && (
            <div className="flex flex-col gap-3">
              {detail.chunks.map((chunk) => (
                <div key={chunk.chunk_id} className="rounded-[var(--radius)] border border-rule p-3">
                  <p className="font-mono text-xs text-ink-muted">
                    {chunk.section ?? 'Untitled section'}
                    {chunk.page !== null ? ` · p.${chunk.page}` : ''}
                  </p>
                  <p className="mt-1.5 whitespace-pre-wrap text-sm text-ink">{chunk.content}</p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
