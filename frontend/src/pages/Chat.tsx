import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react';
import { chatService } from '../services/chat';
import { extractApiError } from '../services/api';
import { useToast } from '../context/ToastContext';
import { MessageBubble, type DisplayMessage } from '../components/chat/MessageBubble';
import { SourcePanel } from '../components/chat/SourcePanel';
import { SuggestedQuestions } from '../components/chat/SuggestedQuestions';
import { EmptyState } from '../components/ui/EmptyState';
import { Skeleton } from '../components/ui/Skeleton';
import { Button } from '../components/ui/Button';
import type { ChatSessionSummary, Source } from '../types/api';

let nextTempId = -1;

export default function Chat() {
  const [sessions, setSessions] = useState<ChatSessionSummary[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [sessionId, setSessionId] = useState<number | undefined>(undefined);
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [question, setQuestion] = useState('');
  const [sending, setSending] = useState(false);
  const [activeSource, setActiveSource] = useState<Source | null>(null);
  const { push } = useToast();
  const scrollRef = useRef<HTMLDivElement>(null);

  const refreshSessions = useCallback(async () => {
    setSessionsLoading(true);
    try {
      const data = await chatService.listSessions();
      setSessions(data.items);
    } catch {
      // The session list is a convenience, not the point — a failure here
      // should not block asking a question.
    } finally {
      setSessionsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshSessions();
  }, [refreshSessions]);

  useEffect(() => {
    const node = scrollRef.current;
    if (node && typeof node.scrollTo === 'function') {
      node.scrollTo({ top: node.scrollHeight, behavior: 'smooth' });
    }
  }, [messages, sending]);

  async function openSession(id: number) {
    try {
      const detail = await chatService.getSession(id);
      setSessionId(detail.id);
      setMessages(detail.messages.map((message) => ({
        id: message.id, role: message.role, content: message.content, sources: message.sources,
      })));
      setActiveSource(null);
    } catch (caught) {
      push(extractApiError(caught), 'error');
    }
  }

  function startNewChat() {
    setSessionId(undefined);
    setMessages([]);
    setActiveSource(null);
  }

  async function ask(text: string) {
    const trimmed = text.trim();
    if (!trimmed || sending) return;

    const optimisticId = nextTempId--;
    setMessages((current) => [
      ...current,
      { id: optimisticId, role: 'user', content: trimmed, sources: null },
    ]);
    setQuestion('');
    setSending(true);

    try {
      const response = await chatService.ask({ question: trimmed, session_id: sessionId });
      setSessionId(response.session_id);
      setMessages((current) => [
        ...current,
        { id: response.message_id, role: 'assistant', content: response.answer, sources: response.sources },
      ]);
      void refreshSessions();
    } catch (caught) {
      setMessages((current) => current.filter((message) => message.id !== optimisticId));
      push(extractApiError(caught), 'error');
    } finally {
      setSending(false);
    }
  }

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    void ask(question);
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault();
      void ask(question);
    }
  }

  const isEmpty = messages.length === 0 && !sending;

  return (
    <div className="flex flex-col lg:h-[calc(100vh-9.5rem)] lg:flex-row lg:overflow-hidden lg:rounded-[var(--radius-lg)] lg:border lg:border-rule">
      <aside className="hidden w-60 min-w-0 shrink-0 flex-col border-r border-rule bg-surface lg:flex">
        <div className="flex items-center justify-between border-b border-rule px-3 py-3">
          <p className="font-mono text-[11px] uppercase tracking-[0.12em] text-ink-muted">
            Conversations
          </p>
          <button
            type="button"
            onClick={startNewChat}
            className="text-xs font-medium text-pen hover:text-[var(--pen-hover)]"
          >
            New
          </button>
        </div>
        <div className="flex-1 overflow-y-auto">
          {sessionsLoading && (
            <div className="flex flex-col gap-2 p-3" aria-hidden="true">
              <Skeleton className="h-8 w-full" />
              <Skeleton className="h-8 w-full" />
            </div>
          )}
          {!sessionsLoading && sessions.length === 0 && (
            <p className="px-3 py-3 text-sm text-ink-muted">No conversations yet.</p>
          )}
          {!sessionsLoading && sessions.map((session) => (
            <button
              key={session.id}
              type="button"
              onClick={() => openSession(session.id)}
              aria-current={session.id === sessionId ? 'true' : undefined}
              className={`block w-full truncate px-3 py-2.5 text-left text-sm ${
                session.id === sessionId
                  ? 'bg-pen-soft text-ink'
                  : 'text-ink-muted hover:bg-surface-sunk hover:text-ink'
              }`}
            >
              {session.title}
            </button>
          ))}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <div ref={scrollRef} className="flex-1 overflow-y-auto px-4 py-6 sm:px-6 lg:min-h-0">
          {isEmpty ? (
            <div className="flex flex-col items-center gap-4 py-8">
              <EmptyState
                title="Ask about your documents"
                description="Answers come only from what you have uploaded, with a citation for every claim."
              />
              <SuggestedQuestions onPick={(text) => void ask(text)} />
            </div>
          ) : (
            <div className="mx-auto flex max-w-2xl min-w-0 flex-col gap-5">
              {messages.map((message) => (
                <MessageBubble key={message.id} message={message} onCite={setActiveSource} />
              ))}
              {sending && (
                <div className="flex flex-col gap-2" aria-hidden="true">
                  <Skeleton className="h-4 w-3/4" />
                  <Skeleton className="h-4 w-1/2" />
                </div>
              )}
            </div>
          )}
        </div>

        <form onSubmit={handleSubmit} className="border-t border-rule px-4 py-3 sm:px-6">
          <div className="mx-auto flex max-w-2xl min-w-0 items-end gap-2">
            <label className="min-w-0 flex-1">
              <span className="sr-only">Your question</span>
              <textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                onKeyDown={handleKeyDown}
                rows={1}
                placeholder="Ask a question about your documents…"
                className="w-full resize-none rounded-[var(--radius)] border border-rule bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-muted"
              />
            </label>
            <Button type="submit" disabled={sending || !question.trim()} loading={sending}>
              Ask
            </Button>
          </div>
        </form>
      </div>

      <SourcePanel source={activeSource} onClose={() => setActiveSource(null)} />
    </div>
  );
}
