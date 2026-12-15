import { apiRequest } from './client';
import type {
  Label,
  PaginatedResponse,
  Task,
  TaskPriority,
  TaskStatus,
  TaskVisibility,
} from './types';

export interface TaskQueryParams {
  q?: string;
  status?: TaskStatus | '';
  priority?: TaskPriority | '';
  assignee?: string;
  label?: string;
  dueFrom?: string;
  dueTo?: string;
  sort?: string;
  page?: number;
}

export interface CreateTaskPayload {
  title: string;
  description?: string;
  priority: TaskPriority;
  dueAt?: string | null;
  assigneeId?: string | null;
  visibility: TaskVisibility;
  labelIds?: string[];
}

export interface UpdateTaskPayload {
  title?: string;
  description?: string | null;
  status?: TaskStatus;
  priority?: TaskPriority;
  dueAt?: string | null;
  visibility?: TaskVisibility;
  labelIds?: string[];
  version: number;
}

export const tasksApi = {
  list(params: TaskQueryParams = {}) {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([key, val]) => {
      if (val !== undefined && val !== '') {
        qs.set(key, String(val));
      }
    });
    const query = qs.toString();
    return apiRequest<PaginatedResponse<Task>>(`/api/tasks${query ? `?${query}` : ''}`);
  },

  getById(id: string) {
    return apiRequest<Task>(`/api/tasks/${encodeURIComponent(id)}`);
  },

  create(payload: CreateTaskPayload) {
    return apiRequest<Task>('/api/tasks', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  update(id: string, payload: UpdateTaskPayload) {
    return apiRequest<Task>(`/api/tasks/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  remove(id: string) {
    return apiRequest<void>(`/api/tasks/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  },

  assign(id: string, assigneeId: string | null) {
    return apiRequest<Task>(`/api/tasks/${encodeURIComponent(id)}/assign`, {
      method: 'POST',
      body: JSON.stringify({ assigneeId }),
    });
  },

  complete(id: string) {
    return apiRequest<Task>(`/api/tasks/${encodeURIComponent(id)}/complete`, {
      method: 'POST',
    });
  },

  listLabels() {
    return apiRequest<Label[]>('/api/tasks/labels');
  },

  createLabel(payload: { name: string; color: string }) {
    return apiRequest<Label>('/api/tasks/labels', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  deleteLabel(id: string) {
    return apiRequest<void>(`/api/tasks/labels/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  },
};
