import { useMemo, useState } from 'react';
import { useDocuments } from '../hooks/useDocuments';
import { UploadDropzone } from '../components/documents/UploadDropzone';
import { DocumentTable } from '../components/documents/DocumentTable';
import { DocumentDetailPanel } from '../components/documents/DocumentDetailPanel';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';
import { DOCUMENT_TYPE_LABELS, type DocumentType } from '../types/api';

export default function Documents() {
  const [search, setSearch] = useState('');
  const [typeFilter, setTypeFilter] = useState<DocumentType | ''>('');
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const filters = useMemo(
    () => ({
      search: search || undefined,
      document_type: typeFilter || undefined,
    }),
    [search, typeFilter],
  );

  const { documents, loading, uploading, upload, remove } = useDocuments(filters);

  return (
    <div className="flex flex-col gap-6">
      <h1 className="font-display text-2xl text-ink">Documents</h1>

      <UploadDropzone onUpload={upload} uploading={uploading} />

      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-[12rem] flex-1 flex-col gap-1.5">
          <span className="text-sm font-medium text-ink">Search</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by filename"
            className="rounded-[var(--radius)] border border-rule bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-muted"
          />
        </label>

        <label className="flex flex-col gap-1.5">
          <span className="text-sm font-medium text-ink">Type</span>
          <select
            value={typeFilter}
            onChange={(event) => setTypeFilter(event.target.value as DocumentType | '')}
            className="rounded-[var(--radius)] border border-rule bg-surface px-2 py-2 text-sm text-ink"
          >
            <option value="">All types</option>
            {Object.entries(DOCUMENT_TYPE_LABELS).map(([value, label]) => (
              <option key={value} value={value}>{label}</option>
            ))}
          </select>
        </label>
      </div>

      {loading && (
        <div className="flex flex-col gap-2" aria-hidden="true">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-11 w-full" />
          ))}
        </div>
      )}

      {!loading && documents.length === 0 && (
        <EmptyState
          title="No documents yet"
          description="Upload a resume and a job description to start asking questions grounded in your own material."
        />
      )}

      {!loading && documents.length > 0 && (
        <DocumentTable documents={documents} onSelect={setSelectedId} onDelete={remove} />
      )}

      <DocumentDetailPanel documentId={selectedId} onClose={() => setSelectedId(null)} />
    </div>
  );
}
