import axios, { AxiosError } from 'axios';
import type { ApiError } from '../types/api';

const TOKEN_KEY = 'rag.token';

export const apiClient = axios.create({
  baseURL: '/api',
  headers: { 'Content-Type': 'application/json' },
});

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

apiClient.interceptors.request.use((config) => {
  const token = getStoredToken();
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

let onUnauthorized: (() => void) | null = null;

export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler;
}

apiClient.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiError>) => {
    if (error.response?.status === 401) {
      setStoredToken(null);
      onUnauthorized?.();
    }
    return Promise.reject(error);
  },
);

/** Turn any failure into a sentence worth showing a person. */
export function extractApiError(error: unknown): string {
  const axiosError = error as AxiosError<ApiError>;

  if (axiosError?.response?.data?.error?.message) {
    return axiosError.response.data.error.message;
  }
  if (axiosError?.response?.status === 413) {
    return 'That file is too large to upload.';
  }
  if (axiosError?.code === 'ERR_NETWORK') {
    return 'Cannot reach the server. Check that the backend is running on port 8000.';
  }
  if (axiosError?.response?.status === 422) {
    return 'Some of the details are invalid. Check the form and try again.';
  }
  return 'Something went wrong. Try again.';
}
