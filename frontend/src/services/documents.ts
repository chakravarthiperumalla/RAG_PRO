import { apiClient } from './api';
import type { DocumentDetail, DocumentList, DocumentType } from '../types/api';

export const documentService = {
  async list(params: { document_type?: DocumentType; search?: string } = {}): Promise<DocumentList> {
    const { data } = await apiClient.get<DocumentList>('/documents', { params });
    return data;
  },

  async upload(file: File, documentType: DocumentType) {
    const form = new FormData();
    form.append('file', file);
    form.append('document_type', documentType);
    const { data } = await apiClient.post('/documents/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return data;
  },

  async get(id: number): Promise<DocumentDetail> {
    const { data } = await apiClient.get<DocumentDetail>(`/documents/${id}`);
    return data;
  },

  async remove(id: number): Promise<void> {
    await apiClient.delete(`/documents/${id}`);
  },
};
