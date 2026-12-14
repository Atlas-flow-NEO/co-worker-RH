import { api } from './client';

export interface LoginRes { access_token: string; user: { id: string; email: string } }

export const login = (email: string, password: string) =>
  api.post<LoginRes>('/auth/login', { email, password }).then(r => r.data);

export const signup = (email: string, password: string, full_name: string) =>
  api.post('/auth/register', { email, password, full_name }).then(r => r.data);

export const getMe = () => api.get('/auth/me').then(r => r.data);

/** E-mail a password-reset link (same answer whether the account exists or not). */
export const forgotPassword = (email: string) =>
  api.post('/auth/forgot-password', { email }).then(r => r.data);

/** Choose a password from an invitation / reset link: the link carries a short-lived access token. */
export const setPasswordFromLink = (link: { access_token: string } | { token_hash: string; type: string }, password: string) =>
  api.post('/auth/set-password', { ...link, password }, { skipRelogin: true }).then(r => r.data);
