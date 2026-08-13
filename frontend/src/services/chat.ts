import { apiClient } from './api';
import type {
  ChatResponse, ChatSession, DocumentType,
} from '../types/api';

export interface AskPayload {
  question: string;
  session_id?: number;
  document_types?: DocumentType[];
  document_ids?: number[];
}

export const chatService = {
  async ask(payload: AskPayload): Promise<ChatResponse> {
    const { data } = await apiClient.post<ChatResponse>('/chat', payload);
    return data;
  },

  async listSessions() {
    const { data } = await apiClient.get<{ total: number; items: Array<{ id: number; title: string; created_at: string }> }>('/chat');
    return data;
  },

  async getSession(id: number): Promise<ChatSession> {
    const { data } = await apiClient.get<ChatSession>(`/chat/${id}`);
    return data;
  },

  async deleteSession(id: number): Promise<void> {
    await apiClient.delete(`/chat/${id}`);
  },
};
