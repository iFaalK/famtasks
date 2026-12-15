import { apiRequest } from './client';
import type { CalendarEvent, CalendarFeedResponse } from './types';

export interface CreateCalendarEventPayload {
  title: string;
  description?: string;
  startsAt: string;
  endsAt: string;
  allDay: boolean;
  taskId?: string | null;
  participantIds?: string[];
}

export const calendarApi = {
  getRange(from: string, to: string) {
    const qs = new URLSearchParams({ from, to });
    return apiRequest<CalendarFeedResponse>(`/api/calendar?${qs.toString()}`);
  },

  createEvent(payload: CreateCalendarEventPayload) {
    return apiRequest<CalendarEvent>('/api/calendar/events', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  },

  updateEvent(id: string, payload: Partial<CreateCalendarEventPayload>) {
    return apiRequest<CalendarEvent>(`/api/calendar/events/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    });
  },

  deleteEvent(id: string) {
    return apiRequest<void>(`/api/calendar/events/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    });
  },

  issueIcalToken() {
    return apiRequest<{ token: string; icalUrl: string }>('/api/calendar/ical-token', {
      method: 'POST',
    });
  },
};
