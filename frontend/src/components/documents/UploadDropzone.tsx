import { useRef, useState, type DragEvent } from 'react';
import { UploadCloud } from 'lucide-react';
import { Button } from '../ui/Button';
import { DOCUMENT_TYPE_LABELS, type DocumentType } from '../../types/api';

const ACCEPTED = '.pdf,.docx,.txt,.md';

export function UploadDropzone({
  onUpload, uploading,
}: {
  onUpload: (file: File, documentType: DocumentType) => Promise<void>;
  uploading: boolean;
}) {
  const [documentType, setDocumentType] = useState<DocumentType>('resume');
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);

  function handleFiles(files: FileList | null) {
    const file = files?.[0];
    if (file) void onUpload(file, documentType);
    if (inputRef.current) inputRef.current.value = '';
  }

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragging(false);
    handleFiles(event.dataTransfer.files);
  }

  return (
    <div className="flex flex-col gap-3">
      <label className="flex items-center gap-2 text-sm">
        <span className="text-ink-muted">Upload as</span>
        <select
          value={documentType}
          onChange={(event) => setDocumentType(event.target.value as DocumentType)}
          className="rounded-[var(--radius)] border border-rule bg-surface px-2 py-1.5 text-sm text-ink"
        >
          {Object.entries(DOCUMENT_TYPE_LABELS).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>

      <div
        onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={onDrop}
        className={`flex flex-col items-center gap-2 rounded-[var(--radius-lg)] border border-dashed px-6 py-10 text-center transition-colors ${
          dragging ? 'border-pen bg-pen-soft' : 'border-rule'
        }`}
      >
        <UploadCloud size={22} className="text-ink-muted" aria-hidden="true" />
        <p className="text-sm text-ink">Drop a file here</p>
        <p className="font-mono text-xs text-ink-muted">PDF · DOCX · TXT · MD · up to 10 MB</p>

        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED}
          className="sr-only"
          id="document-file-input"
          onChange={(event) => handleFiles(event.target.files)}
        />
        <Button
          type="button"
          variant="secondary"
          loading={uploading}
          onClick={() => inputRef.current?.click()}
          className="mt-1"
        >
          Choose a file
        </Button>
      </div>
    </div>
  );
}
