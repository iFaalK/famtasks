import { apiRequest, getAccessToken, USE_MOCKS } from './client';
import type { AnalyticsSummary, MemberProductivity, TrendPoint } from './types';

export const analyticsApi = {
  getSummary(from: string, to: string) {
    const qs = new URLSearchParams({ from, to });
    return apiRequest<AnalyticsSummary>(`/api/analytics/summary?${qs.toString()}`);
  },

  getMembers(from: string, to: string) {
    const qs = new URLSearchParams({ from, to });
    return apiRequest<MemberProductivity[]>(`/api/analytics/members?${qs.toString()}`);
  },

  getTrend(period: 'week' | 'day' = 'week') {
    return apiRequest<TrendPoint[]>(`/api/analytics/trend?period=${period}`);
  },

  async downloadCsvReport(from: string, to: string) {
    if (USE_MOCKS) {
      const csv = 'user,task,completed_at\nОлександр,Купити продукти,2026-12-15T12:00:00Z\n';
      const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `famtasks-report-${from.slice(0, 10)}_${to.slice(0, 10)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      return;
    }

    const qs = new URLSearchParams({ from, to, format: 'csv' });
    const base = import.meta.env.VITE_API_BASE_URL || '';
    const token = getAccessToken();
    const res = await fetch(`${base}/api/analytics/report?${qs.toString()}`, {
      credentials: 'include',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) {
      throw new Error(`Failed to export CSV (${res.status})`);
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `famtasks-report-${from.slice(0, 10)}_${to.slice(0, 10)}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  },
};
