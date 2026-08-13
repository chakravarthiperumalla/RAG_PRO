/** Mirrors of the backend Pydantic schemas. Keep in step with app/schemas/. */

export type DocumentType =
  | 'resume' | 'job_description' | 'company_info' | 'interview_prep' | 'other';

export type ProcessingStatus = 'pending' | 'processing' | 'completed' | 'failed';

export interface User {
  id: number;
  email: string;
  full_name: string;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface DocumentSummary {
  id: number;
  filename: string;
  document_type: DocumentType;
  file_type: string;
  size_bytes: number;
  processing_status: ProcessingStatus;
  chunk_count: number;
  error_message: string | null;
  upload_date: string;
}

export interface ChunkPreview {
  chunk_id: string;
  chunk_index: number;
  section: string | null;
  page: number | null;
  content: string;
}

export interface DocumentDetail extends DocumentSummary {
  chunks: ChunkPreview[];
}

export interface DocumentList {
  total: number;
  items: DocumentSummary[];
}

export interface Source {
  index: number;
  document_id: number;
  filename: string;
  page: number | null;
  section: string | null;
  chunk_id: string;
  similarity: number;
  content: string;
}

export interface ChatResponse {
  session_id: number;
  message_id: number;
  answer: string;
  sources: Source[];
  grounded: boolean;
  latency_ms: number;
}

export interface ChatMessage {
  id: number;
  role: 'user' | 'assistant';
  content: string;
  sources: Source[] | null;
  created_at: string;
}

export interface ChatSession {
  id: number;
  title: string;
  created_at: string;
  messages: ChatMessage[];
}

export interface ChatSessionSummary {
  id: number;
  title: string;
  created_at: string;
}

export interface DashboardSummary {
  total_documents: number;
  resumes: number;
  job_descriptions: number;
  total_chunks: number;
  chat_sessions: number;
  documents_by_type: Record<string, number>;
  recent_documents: DocumentSummary[];
  recent_sessions: ChatSessionSummary[];
}

export interface ApiError {
  error: { code: string; message: string; details: Record<string, unknown> };
}

export const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  resume: 'Resume',
  job_description: 'Job description',
  company_info: 'Company info',
  interview_prep: 'Interview prep',
  other: 'Other',
};
