import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Chat from './Chat';
import { ToastProvider } from '../context/ToastContext';
import { chatService } from '../services/chat';

vi.mock('../services/chat', () => ({
  chatService: { ask: vi.fn(), listSessions: vi.fn(), getSession: vi.fn(), deleteSession: vi.fn() },
}));

function renderChat() {
  return render(
    <MemoryRouter>
      <ToastProvider>
        <Chat />
      </ToastProvider>
    </MemoryRouter>,
  );
}

describe('Chat', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(chatService.listSessions).mockResolvedValue({ total: 0, items: [] });
  });

  it('shows the empty state first', async () => {
    renderChat();
    expect(await screen.findByText('Ask about your documents')).toBeInTheDocument();
  });

  it('sends a question and shows the grounded answer', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: true, latency_ms: 900,
      answer: 'You know Java and Spring Boot [1].',
      sources: [{
        index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
        chunk_id: '10:0', similarity: 0.81, content: 'Java, Spring Boot, MySQL',
      }],
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'What are my skills?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    expect(await screen.findByText(/You know Java and Spring Boot/)).toBeInTheDocument();
    await waitFor(() => expect(chatService.ask).toHaveBeenCalled());
  });

  it('opens the source panel when a citation is clicked', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: true, latency_ms: 900,
      answer: 'You know Java [1].',
      sources: [{
        index: 1, document_id: 10, filename: 'resume.pdf', page: 2, section: 'Skills',
        chunk_id: '10:0', similarity: 0.81, content: 'Java, Spring Boot, MySQL',
      }],
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'skills?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    await userEvent.click(await screen.findByRole('button', { name: /Show source 1/ }));
    expect(await screen.findByRole('dialog', { name: /Source 1 from resume.pdf/ })).toBeInTheDocument();
    expect(screen.getByText('Java, Spring Boot, MySQL')).toBeInTheDocument();
  });

  it('shows the ungrounded notice when nothing was retrieved', async () => {
    vi.mocked(chatService.ask).mockResolvedValue({
      session_id: 1, message_id: 2, grounded: false, latency_ms: 30, sources: [],
      answer: "I couldn't find enough evidence in your uploaded documents to answer this confidently.",
    });

    renderChat();
    await userEvent.type(screen.getByLabelText('Your question'), 'Do I know Haskell?');
    await userEvent.click(screen.getByRole('button', { name: 'Ask' }));

    expect(await screen.findByText(/couldn't find enough evidence/)).toBeInTheDocument();
    expect(screen.getByText(/not drawn from your documents/)).toBeInTheDocument();
  });
});
