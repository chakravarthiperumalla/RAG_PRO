import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { extractApiError } from '../services/api';
import { Button } from '../components/ui/Button';
import { Field } from '../components/ui/Field';

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setError('');

    if (password.length < 8) {
      setError('Use at least 8 characters.');
      return;
    }

    setSubmitting(true);
    try {
      await register({ email, password, full_name: fullName });
      navigate('/dashboard', { replace: true });
    } catch (caught) {
      setError(extractApiError(caught));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-4">
      <div className="w-full max-w-sm">
        <p className="font-mono text-xs uppercase tracking-[0.14em] text-ink-muted">
          Resume RAG
        </p>
        <h1 className="mt-2 font-display text-3xl font-semibold text-ink">
          Create your account
        </h1>
        <p className="mt-1 text-sm text-ink-muted">
          Your documents stay yours. Nobody else can query them.
        </p>

        <form onSubmit={onSubmit} className="mt-7 flex flex-col gap-4" noValidate>
          <Field
            label="Full name" name="full_name" autoComplete="name" required
            value={fullName} onChange={(event) => setFullName(event.target.value)}
          />
          <Field
            label="Email" type="email" name="email" autoComplete="email" required
            value={email} onChange={(event) => setEmail(event.target.value)}
          />
          <Field
            label="Password" type="password" name="password" autoComplete="new-password"
            required hint="At least 8 characters"
            value={password} onChange={(event) => setPassword(event.target.value)}
          />

          {error && (
            <p role="alert" className="rounded-[var(--radius)] bg-gap-soft px-3 py-2 text-sm text-gap">
              {error}
            </p>
          )}

          <Button type="submit" loading={submitting}>Create account</Button>
        </form>

        <p className="mt-5 text-sm text-ink-muted">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-pen underline underline-offset-2">
            Sign in
          </Link>
        </p>
      </div>
    </main>
  );
}
