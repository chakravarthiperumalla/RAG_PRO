import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { dashboardService } from '../services/dashboard';
import { extractApiError } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { useToast } from '../context/ToastContext';
import { Card } from '../components/ui/Card';
import { Skeleton } from '../components/ui/Skeleton';
import { EmptyState } from '../components/ui/EmptyState';
import { Button } from '../components/ui/Button';
import { StatusChip } from '../components/ui/StatusChip';
import type { DashboardSummary } from '../types/api';

function formatDate(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  });
}

export default function Dashboard() {
  const { user } = useAuth();
  const { push } = useToast();
  const navigate = useNavigate();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;

    async function load() {
      setLoading(true);
      try {
        const data = await dashboardService.get();
        if (!cancelled) setSummary(data);
      } catch (caught) {
        if (!cancelled) push(extractApiError(caught), 'error');
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
  }, [push]);

  const firstName = user?.full_name?.split(' ')[0] ?? '';

  const stats = summary
    ? [
        { label: 'Documents', value: summary.total_documents },
        { label: 'Resumes', value: summary.resumes },
        { label: 'Job descriptions', value: summary.job_descriptions },
        { label: 'Indexed passages', value: summary.total_chunks },
      ]
    : [];

  return (
    <div className="flex flex-col gap-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
          Welcome back, {firstName}
        </p>
        <h1 className="font-display text-2xl text-ink">Dashboard</h1>
      </div>

      {loading && (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4" aria-hidden="true">
          {[0, 1, 2, 3].map((index) => (
            <Skeleton key={index} className="h-24 w-full" />
          ))}
        </div>
      )}

      {!loading && summary && (
        <>
          <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
            {stats.map((stat) => (
              <Card key={stat.label}>
                <p className="font-display text-3xl text-ink">{stat.value}</p>
                <p className="font-mono text-xs uppercase tracking-wider text-ink-muted">
                  {stat.label}
                </p>
              </Card>
            ))}
          </div>

          {summary.total_documents === 0 ? (
            <EmptyState
              title="Nothing indexed yet"
              description="Upload a resume and a job description, then ask your first question."
              action={<Button onClick={() => navigate('/documents')}>Go to documents</Button>}
            />
          ) : (
            <div className="grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
              <Card title="Recent documents" className="min-w-0">
                {summary.recent_documents.length === 0 ? (
                  <p className="text-sm text-ink-muted">No documents yet.</p>
                ) : (
                  <ul className="flex min-w-0 flex-col gap-1">
                    {summary.recent_documents.map((document) => (
                      <li key={document.id} className="min-w-0">
                        <Link
                          to="/chat"
                          className="flex min-w-0 items-center justify-between gap-3 rounded-[var(--radius)] px-2 py-2 -mx-2 text-sm hover:bg-surface-sunk"
                        >
                          <span className="min-w-0 truncate text-ink">{document.filename}</span>
                          <StatusChip status={document.processing_status} />
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card title="Recent conversations" className="min-w-0">
                {summary.recent_sessions.length === 0 ? (
                  <p className="text-sm text-ink-muted">No conversations yet.</p>
                ) : (
                  <ul className="flex min-w-0 flex-col gap-1">
                    {summary.recent_sessions.map((session) => (
                      <li key={session.id} className="min-w-0">
                        <Link
                          to="/chat"
                          className="flex min-w-0 items-center justify-between gap-3 rounded-[var(--radius)] px-2 py-2 -mx-2 text-sm hover:bg-surface-sunk"
                        >
                          <span className="min-w-0 truncate text-ink">{session.title}</span>
                          <span className="shrink-0 font-mono text-xs text-ink-muted">
                            {formatDate(session.created_at)}
                          </span>
                        </Link>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>
          )}
        </>
      )}
    </div>
  );
}
