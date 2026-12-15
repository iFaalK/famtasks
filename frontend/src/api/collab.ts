import { apiRequest } from './client';
import type { ActivityItem, Comment, PaginatedResponse } from './types';

export const collabApi = {
  listComments(taskId: string) {
    return apiRequest<Comment[]>(`/api/collab/comments?taskId=${encodeURIComponent(taskId)}`);
  },

  addComment(taskId: string, body: string) {
    return apiRequest<Comment>('/api/collab/comments', {
      method: 'POST',
      body: JSON.stringify({ taskId, body }),
    });
  },

  updateComment(id: string, body: string) {
    return apiRequest<Comment>(`/api/collab/comments/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify({ body }),
    });
  },

  deleteComment(id: string) {
    return apiRequest<void>(`/api/collab/comments/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  },

  listActivity(page = 1) {
    return apiRequest<PaginatedResponse<ActivityItem>>(`/api/collab/activity?page=${page}`);
  },
};
