import { useState } from 'react';
import { Outlet } from 'react-router-dom';
import { LogOut, Menu, X } from 'lucide-react';
import { Sidebar } from '../components/Sidebar';
import { ThemeToggle } from '../components/ThemeToggle';
import { useAuth } from '../context/AuthContext';

export function AppLayout() {
  const { user, logout } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-paper">
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-rule bg-surface px-4">
        <button
          type="button"
          onClick={() => setMobileOpen((open) => !open)}
          aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          aria-expanded={mobileOpen}
          className="text-ink-muted hover:text-ink lg:hidden"
        >
          {mobileOpen ? <X size={18} /> : <Menu size={18} />}
        </button>

        <span className="font-display text-base font-semibold tracking-tight text-ink">
          Resume RAG
        </span>

        <div className="ml-auto flex items-center gap-3">
          <ThemeToggle />
          <span className="hidden text-sm text-ink-muted sm:inline">{user?.full_name}</span>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-1.5 text-sm text-ink-muted hover:text-ink"
          >
            <LogOut size={15} aria-hidden="true" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        </div>
      </header>

      <div className="flex">
        <aside className="hidden w-56 shrink-0 border-r border-rule bg-surface lg:block">
          <div className="sticky top-14">
            <Sidebar />
          </div>
        </aside>

        {mobileOpen && (
          <>
            <div
              className="fixed inset-0 top-14 z-20 bg-black/30 lg:hidden"
              onClick={() => setMobileOpen(false)}
              aria-hidden="true"
            />
            <aside className="fixed left-0 top-14 z-30 h-[calc(100vh-3.5rem)] w-56 border-r border-rule bg-surface lg:hidden">
              <Sidebar onNavigate={() => setMobileOpen(false)} />
            </aside>
          </>
        )}

        <main className="min-w-0 flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
