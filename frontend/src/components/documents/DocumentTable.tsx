import { Trash2 } from 'lucide-react';
import { StatusChip } from '../ui/StatusChip';
import { DOCUMENT_TYPE_LABELS, type DocumentSummary } from '../../types/api';

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function DocumentTable({
  documents, onSelect, onDelete,
}: {
  documents: DocumentSummary[];
  onSelect: (id: number) => void;
  onDelete: (id: number, filename: string) => void;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[42rem] border-collapse text-sm">
        <thead>
          <tr className="border-b border-rule text-left">
            {['Document', 'Type', 'Size', 'Chunks', 'Status', ''].map((heading) => (
              <th
                key={heading}
                scope="col"
                className="px-3 py-2 font-mono text-[11px] uppercase tracking-wider text-ink-muted"
              >
                {heading}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {documents.map((document) => (
            <tr key={document.id} className="border-b border-rule last:border-0">
              <td className="px-3 py-2.5">
                <button
                  type="button"
                  onClick={() => onSelect(document.id)}
                  className="text-left font-medium text-ink hover:text-pen hover:underline"
                >
                  {document.filename}
                </button>
                {document.error_message && (
                  <p className="mt-0.5 text-xs text-gap">{document.error_message}</p>
                )}
              </td>
              <td className="px-3 py-2.5 text-ink-muted">
                {DOCUMENT_TYPE_LABELS[document.document_type]}
              </td>
              <td className="px-3 py-2.5 font-mono text-xs text-ink-muted">
                {formatSize(document.size_bytes)}
              </td>
              <td className="px-3 py-2.5 font-mono text-xs text-ink-muted">
                {document.chunk_count}
              </td>
              <td className="px-3 py-2.5">
                <StatusChip status={document.processing_status} />
              </td>
              <td className="px-3 py-2.5 text-right">
                <button
                  type="button"
                  onClick={() => onDelete(document.id, document.filename)}
                  aria-label={`Delete ${document.filename}`}
                  className="text-ink-muted hover:text-gap"
                >
                  <Trash2 size={15} aria-hidden="true" />
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
