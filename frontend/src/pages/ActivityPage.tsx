import React, { useCallback, useEffect, useState } from 'react';
import { collabApi } from '../api/collab';
import { useRealtime } from '../context/RealtimeContext';
import type { ActivityItem } from '../api/types';

export const ActivityPage: React.FC = () => {
  const { subscribe } = useRealtime();
  const [items, setItems] = useState<ActivityItem[]>([]);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);

  const load = useCallback(async () => {
    const res = await collabApi.listActivity(page);
    setItems(res.items);
    setTotalPages(res.totalPages || 1);
  }, [page]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    return subscribe(() => {
      if (page === 1) load();
    });
  }, [subscribe, page, load]);

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Стрічка активності</h1>
          <p className="text-muted">Історія дій учасників сім&apos;ї в реальному часі</p>
        </div>
      </div>

      <div className="card">
        {items.length === 0 ? (
          <p className="text-muted">Поки що немає подій.</p>
        ) : (
          <ul className="activity-list">
            {items.map((item) => (
              <li key={item.id} className="activity-item">
                <div>
                  <strong>{item.actorName || item.actorId}</strong> — {item.action}
                  {item.taskTitle ? ` «${item.taskTitle}»` : ''}
                </div>
                <span className="text-muted">
                  {new Date(item.occurredAt).toLocaleString('uk-UA')}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {totalPages > 1 && (
        <div className="pagination">
          <button
            type="button"
            className="btn btn-outline"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Назад
          </button>
          <span>
            Сторінка {page} з {totalPages}
          </span>
          <button
            type="button"
            className="btn btn-outline"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => p + 1)}
          >
            Далі
          </button>
        </div>
      )}
    </div>
  );
};
