import type { ReactNode } from 'react';

export function Card({
  title, action, children, className = '',
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-[var(--radius-lg)] border border-rule bg-surface ${className}`}>
      {(title || action) && (
        <header className="flex items-center justify-between border-b border-rule px-4 py-3">
          {title && (
            <h2 className="font-mono text-xs uppercase tracking-[0.12em] text-ink-muted">
              {title}
            </h2>
          )}
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}
