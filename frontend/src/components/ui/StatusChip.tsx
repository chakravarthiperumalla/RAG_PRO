import type { ProcessingStatus } from '../../types/api';

const STYLES: Record<ProcessingStatus, { label: string; className: string }> = {
  pending: { label: 'Queued', className: 'bg-surface-sunk text-ink-muted' },
  processing: { label: 'Processing', className: 'bg-pen-soft text-pen' },
  completed: { label: 'Ready', className: 'bg-ok-soft text-ok' },
  failed: { label: 'Failed', className: 'bg-gap-soft text-gap' },
};

export function StatusChip({ status }: { status: ProcessingStatus }) {
  const { label, className } = STYLES[status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 font-mono text-[11px] uppercase tracking-wider ${className}`}
    >
      {label}
    </span>
  );
}
