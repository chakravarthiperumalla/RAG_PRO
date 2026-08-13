import { NavLink } from 'react-router-dom';
import {
  Briefcase, FileText, LayoutDashboard, MessageSquare, ScanLine, Settings2, Sparkles,
} from 'lucide-react';

const LINKS = [
  { to: '/dashboard', label: 'Dashboard', Icon: LayoutDashboard, ready: true },
  { to: '/documents', label: 'Documents', Icon: FileText, ready: true },
  { to: '/chat', label: 'Chat', Icon: MessageSquare, ready: true },
  { to: '/jobs', label: 'Job applications', Icon: Briefcase, ready: false },
  { to: '/ats', label: 'ATS analyser', Icon: ScanLine, ready: false },
  { to: '/interview', label: 'Interview prep', Icon: Sparkles, ready: false },
  { to: '/settings', label: 'Settings', Icon: Settings2, ready: true },
];

export function Sidebar({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex h-full flex-col gap-1 p-3">
      {LINKS.map(({ to, label, Icon, ready }) =>
        ready ? (
          <NavLink
            key={to}
            to={to}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-2.5 rounded-[var(--radius)] px-2.5 py-2 text-sm transition-colors ${
                isActive
                  ? 'bg-pen-soft font-medium text-pen'
                  : 'text-ink-muted hover:bg-surface-sunk hover:text-ink'
              }`
            }
          >
            <Icon size={16} aria-hidden="true" />
            {label}
          </NavLink>
        ) : (
          <span
            key={to}
            aria-disabled="true"
            title="Arrives in the next slice"
            className="flex cursor-default items-center gap-2.5 rounded-[var(--radius)] px-2.5 py-2 text-sm text-ink-muted opacity-45"
          >
            <Icon size={16} aria-hidden="true" />
            {label}
          </span>
        ),
      )}
    </nav>
  );
}
