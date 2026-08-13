import { useCallback, useEffect, useState } from 'react';
import { documentService } from '../services/documents';
import { extractApiError } from '../services/api';
import { useToast } from '../context/ToastContext';
import type { DocumentSummary, DocumentType } from '../types/api';

export function useDocuments(filters: { document_type?: DocumentType; search?: string }) {
  const [documents, setDocuments] = useState<DocumentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState('');
  const { push } = useToast();

  const refresh = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await documentService.list(filters);
      setDocuments(data.items);
    } catch (caught) {
      setError(extractApiError(caught));
    } finally {
      setLoading(false);
    }
  }, [filters.document_type, filters.search]);

  useEffect(() => {
    const timer = window.setTimeout(() => void refresh(), filters.search ? 300 : 0);
    return () => window.clearTimeout(timer);
  }, [refresh, filters.search]);

  const upload = useCallback(
    async (file: File, documentType: DocumentType) => {
      setUploading(true);
      try {
        await documentService.upload(file, documentType);
        push(`${file.name} is ready to query.`);
        await refresh();
      } catch (caught) {
        push(extractApiError(caught), 'error');
      } finally {
        setUploading(false);
      }
    },
    [push, refresh],
  );

  const remove = useCallback(
    async (id: number, filename: string) => {
      try {
        await documentService.remove(id);
        push(`Deleted ${filename}.`);
        await refresh();
      } catch (caught) {
        push(extractApiError(caught), 'error');
      }
    },
    [push, refresh],
  );

  return { documents, total: documents.length, loading, uploading, error, refresh, upload, remove };
}
