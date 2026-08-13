import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import Login from './Login';
import { AuthProvider } from '../context/AuthContext';
import { authService } from '../services/auth';

vi.mock('../services/auth', () => ({
  authService: { login: vi.fn(), register: vi.fn(), me: vi.fn() },
}));

function renderLogin() {
  return render(
    <MemoryRouter>
      <AuthProvider>
        <Login />
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe('Login', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  it('renders the form', () => {
    renderLogin();
    expect(screen.getByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
    expect(screen.getByLabelText('Email')).toBeInTheDocument();
    expect(screen.getByLabelText('Password')).toBeInTheDocument();
  });

  it('submits the credentials', async () => {
    vi.mocked(authService.login).mockResolvedValue({
      access_token: 'token', token_type: 'bearer', expires_in_minutes: 60,
      user: { id: 1, email: 'a@b.com', full_name: 'A', created_at: '2026-01-01T00:00:00Z' },
    });

    renderLogin();
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.com');
    await userEvent.type(screen.getByLabelText('Password'), 'Str0ngPass!');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    await waitFor(() => {
      expect(authService.login).toHaveBeenCalledWith('a@b.com', 'Str0ngPass!');
    });
  });

  it('shows the server error message', async () => {
    vi.mocked(authService.login).mockRejectedValue({
      response: { status: 401, data: { error: { code: 'auth_error', message: 'Incorrect email or password.', details: {} } } },
    });

    renderLogin();
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.com');
    await userEvent.type(screen.getByLabelText('Password'), 'wrong');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(await screen.findByRole('alert')).toHaveTextContent('Incorrect email or password.');
  });
});
