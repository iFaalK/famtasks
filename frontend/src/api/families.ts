import { apiRequest } from './client';
import type { Family, InvitationResponse, Role } from './types';

export const familiesApi = {
  createFamily(name: string) {
    return apiRequest<{ family: Family; accessToken?: string }>('/api/users/families', {
      method: 'POST',
      body: JSON.stringify({ name }),
    });
  },

  getMyFamily() {
    return apiRequest<Family>('/api/users/families/me');
  },

  createInvitation() {
    return apiRequest<InvitationResponse>('/api/users/families/me/invitations', {
      method: 'POST',
    });
  },

  acceptInvitation(token: string) {
    return apiRequest<{ family: Family; accessToken?: string }>(
      `/api/users/invitations/${encodeURIComponent(token)}/accept`,
      { method: 'POST' }
    );
  },

  changeMemberRole(userId: string, role: Role) {
    return apiRequest<void>(`/api/users/families/me/members/${encodeURIComponent(userId)}`, {
      method: 'PATCH',
      body: JSON.stringify({ role }),
    });
  },

  removeMember(userId: string) {
    return apiRequest<void>(`/api/users/families/me/members/${encodeURIComponent(userId)}`, {
      method: 'DELETE',
    });
  },
};
