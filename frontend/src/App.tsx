import { ThemeToggle } from './components/ThemeToggle';

function App() {
  return (
    <div className="min-h-screen bg-paper text-ink">
      <header className="flex items-center justify-between border-b border-rule px-6 py-4">
        <h1 className="font-display text-2xl">Resume RAG Assistant</h1>
        <ThemeToggle />
      </header>
      <main className="px-6 py-10">
        <p className="max-w-prose text-ink-muted">
          Scaffold placeholder. The app shell, routes, and pages arrive in later tasks.
        </p>
        <p className="mt-4 max-w-prose">
          Every claim this assistant makes traces back to a{' '}
          <span className="evidence-mark">retrieved passage</span> like this one.
        </p>
        <p className="mt-4 font-mono text-sm text-ink-muted">
          chunk_id: 8f3a21 · similarity: 0.842 · page: 3
        </p>
      </main>
    </div>
  );
}

export default App;
