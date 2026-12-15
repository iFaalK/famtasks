import { apiRequest } from './client';
import type { User } from './types';

export interface AuthResponse {
  accessToken: string;
  user: User;
}

export const authApi = {
  register(payload: { email: string; password: string; displayName: string }) {
    return apiRequest<AuthResponse>('/api/users/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuthRefresh: true,
    });
  },

  login(payload: { email: string; password: string }) {
    return apiRequest<AuthResponse>('/api/users/auth/login', {
      method: 'POST',
      body: JSON.stringify(payload),
      skipAuthRefresh: true,
    });
  },

  refresh() {
    return apiRequest<{ accessToken: string }>('/api/users/auth/refresh', {
      method: 'POST',
      skipAuthRefresh: true,
    });
  },

  logout() {
    return apiRequest<void>('/api/users/auth/logout', {
      method: 'POST',
    });
  },

  getMe() {
    return apiRequest<User>('/api/users/me');
  },

  getGoogleAuthUrl() {
    return `${import.meta.env.VITE_API_BASE_URL || ''}/api/users/auth/google`;
  },
};
