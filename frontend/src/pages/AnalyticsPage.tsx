import React, { useCallback, useEffect, useState } from 'react';
import {
  BarElement,
  CategoryScale,
  Chart as ChartJS,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Title,
  Tooltip,
} from 'chart.js';
import { Bar, Line } from 'react-chartjs-2';
import { Download } from 'lucide-react';
import { analyticsApi } from '../api/analytics';
import type { AnalyticsSummary, MemberProductivity, TrendPoint } from '../api/types';

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  BarElement,
  Title,
  Tooltip,
  Legend
);

export const AnalyticsPage: React.FC = () => {
  const today = new Date().toISOString().slice(0, 10);
  const monthAgo = new Date(Date.now() - 30 * 86400_000).toISOString().slice(0, 10);

  const [from, setFrom] = useState(monthAgo);
  const [to, setTo] = useState(today);
  const [summary, setSummary] = useState<AnalyticsSummary | null>(null);
  const [members, setMembers] = useState<MemberProductivity[]>([]);
  const [trend, setTrend] = useState<TrendPoint[]>([]);

  const loadAnalytics = useCallback(async () => {
    const [sum, mem, tr] = await Promise.all([
      analyticsApi.getSummary(from, to),
      analyticsApi.getMembers(from, to),
      analyticsApi.getTrend('week'),
    ]);
    setSummary(sum);
    setMembers(mem);
    setTrend(tr);
  }, [from, to]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const trendData = {
    labels: trend.map((p) => p.period),
    datasets: [
      {
        label: 'Створено',
        data: trend.map((p) => p.createdCount),
        borderColor: '#6d28d9',
        backgroundColor: 'rgba(109, 40, 217, 0.15)',
      },
      {
        label: 'Виконано',
        data: trend.map((p) => p.completedCount),
        borderColor: '#10b981',
        backgroundColor: 'rgba(16, 185, 129, 0.15)',
      },
    ],
  };

  const memberData = {
    labels: members.map((m) => m.displayName),
    datasets: [
      {
        label: 'Виконано завдань',
        data: members.map((m) => m.completedCount),
        backgroundColor: '#6d28d9',
      },
    ],
  };

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Аналітика та звіти</h1>
          <p className="text-muted">Продуктивність сім&apos;ї, тренди по тижнях та експорт у CSV</p>
        </div>
        <div className="header-actions">
          <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
          <input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => analyticsApi.downloadCsvReport(from, to)}
          >
            <Download size={16} />
            Звіт CSV
          </button>
        </div>
      </div>

      {summary && (
        <div className="kpi-grid">
          <div className="card kpi-card">
            <span className="text-muted">Створено</span>
            <strong>{summary.createdCount}</strong>
          </div>
          <div className="card kpi-card">
            <span className="text-muted">Виконано</span>
            <strong>{summary.completedCount}</strong>
          </div>
          <div className="card kpi-card">
            <span className="text-muted">Прострочено</span>
            <strong className="text-danger">{summary.overdueCount}</strong>
          </div>
          <div className="card kpi-card">
            <span className="text-muted">Середній час (год)</span>
            <strong>{summary.avgCompletionHours.toFixed(1)}</strong>
          </div>
        </div>
      )}

      <div className="charts-grid">
        <div className="card chart-card">
          <h3>Динаміка по тижнях</h3>
          <Line data={trendData} />
        </div>
        <div className="card chart-card">
          <h3>Продуктивність учасників</h3>
          <Bar data={memberData} />
        </div>
      </div>
    </div>
  );
};
