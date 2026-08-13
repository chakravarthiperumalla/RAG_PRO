import { useAuth } from '../context/AuthContext';
import { ThemeToggle } from '../components/ThemeToggle';
import { Card } from '../components/ui/Card';

export default function Settings() {
  const { user } = useAuth();

  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="font-display text-2xl font-semibold text-ink">Settings</h1>

      <div className="mt-6 flex flex-col gap-4">
        <Card title="Account">
          <dl className="grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
            <dt className="text-ink-muted">Name</dt>
            <dd className="text-ink">{user?.full_name}</dd>
            <dt className="text-ink-muted">Email</dt>
            <dd className="font-mono text-ink">{user?.email}</dd>
          </dl>
        </Card>

        <Card title="Appearance">
          <div className="flex items-center justify-between gap-4">
            <p className="text-sm text-ink-muted">
              System follows your operating system setting.
            </p>
            <ThemeToggle />
          </div>
        </Card>
      </div>
    </div>
  );
}
