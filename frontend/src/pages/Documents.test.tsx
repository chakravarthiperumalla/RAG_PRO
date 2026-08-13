import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Documents from './Documents';
import { ToastProvider } from '../context/ToastContext';
import { documentService } from '../services/documents';
import type { DocumentSummary } from '../types/api';

vi.mock('../services/documents', () => ({
  documentService: { list: vi.fn(), upload: vi.fn(), get: vi.fn(), remove: vi.fn() },
}));

const RESUME: DocumentSummary = {
  id: 1, filename: 'resume.pdf', document_type: 'resume', file_type: 'pdf',
  size_bytes: 24576, processing_status: 'completed', chunk_count: 7,
  error_message: null, upload_date: '2026-08-12T10:00:00Z',
};

function renderPage() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Documents />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('Documents', () => {
  beforeEach(() => vi.clearAllMocks());

  it('shows the empty state when there is nothing', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 0, items: [] });
    renderPage();
    expect(await screen.findByText('No documents yet')).toBeInTheDocument();
  });

  it('lists documents with their status and chunk count', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 1, items: [RESUME] });
    renderPage();

    expect(await screen.findByText('resume.pdf')).toBeInTheDocument();
    expect(screen.getByText('Ready')).toBeInTheDocument();
    expect(screen.getByText('7')).toBeInTheDocument();
  });

  it('uploads a chosen file', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 0, items: [] });
    vi.mocked(documentService.upload).mockResolvedValue(RESUME);
    renderPage();

    await screen.findByText('No documents yet');
    const file = new File(['SKILLS\nJava'], 'resume.txt', { type: 'text/plain' });
    await userEvent.upload(document.getElementById('document-file-input') as HTMLInputElement, file);

    await waitFor(() => expect(documentService.upload).toHaveBeenCalled());
  });

  it('deletes a document', async () => {
    vi.mocked(documentService.list).mockResolvedValue({ total: 1, items: [RESUME] });
    vi.mocked(documentService.remove).mockResolvedValue(undefined);
    renderPage();

    await userEvent.click(await screen.findByRole('button', { name: 'Delete resume.pdf' }));
    await waitFor(() => expect(documentService.remove).toHaveBeenCalledWith(1));
  });

  it('surfaces a failed document error', async () => {
    vi.mocked(documentService.list).mockResolvedValue({
      total: 1,
      items: [{ ...RESUME, processing_status: 'failed', chunk_count: 0,
                error_message: 'The document contains no readable text.' }],
    });
    renderPage();

    expect(await screen.findByText('Failed')).toBeInTheDocument();
    expect(screen.getByText(/no readable text/)).toBeInTheDocument();
  });
});
