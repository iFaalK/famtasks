import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Lock, Plus, Search, Tag } from 'lucide-react';
import { tasksApi, type TaskQueryParams } from '../api/tasks';
import { LabelsModal } from '../components/LabelsModal';
import { TaskModal } from '../components/TaskModal';
import { useAuth } from '../context/AuthContext';
import { useRealtime } from '../context/RealtimeContext';
import type { Label, Task, TaskPriority, TaskStatus } from '../api/types';

const STATUS_LABELS: Record<TaskStatus, string> = {
  todo: 'До виконання',
  in_progress: 'У роботі',
  done: 'Виконано',
};

const PRIORITY_LABELS: Record<TaskPriority, string> = {
  low: 'Низький',
  medium: 'Середній',
  high: 'Високий',
};

export const TasksPage: React.FC = () => {
  const { family } = useAuth();
  const { subscribe } = useRealtime();

  const [tasks, setTasks] = useState<Task[]>([]);
  const [labels, setLabels] = useState<Label[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);

  const [filters, setFilters] = useState<TaskQueryParams>({
    q: '',
    status: '',
    priority: '',
    assignee: '',
    label: '',
    dueFrom: '',
    dueTo: '',
    sort: 'due_at:asc',
    page: 1,
  });

  const [selectedTask, setSelectedTask] = useState<Task | null | undefined>(undefined);
  const [showLabelsModal, setShowLabelsModal] = useState(false);

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [taskRes, labelList] = await Promise.all([
        tasksApi.list(filters),
        tasksApi.listLabels(),
      ]);
      setTasks(taskRes.items);
      setTotal(taskRes.total);
      setTotalPages(taskRes.totalPages || 1);
      setLabels(labelList);
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.type.startsWith('task.')) {
        loadData();
      }
    });
  }, [subscribe, loadData]);

  const handleComplete = async (e: React.MouseEvent, task: Task) => {
    e.stopPropagation();
    await tasksApi.complete(task.id);
    loadData();
  };

  const memberName = (id: string | null) =>
    family?.members.find((m) => m.userId === id)?.displayName || 'Не призначено';

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Завдання ({total})</h1>
          <p className="text-muted">Сімейний список завдань з пошуком та миттєвим оновленням</p>
        </div>
        <div className="header-actions">
          <button
            type="button"
            className="btn btn-outline"
            onClick={() => setShowLabelsModal(true)}
          >
            <Tag size={16} />
            Мітки
          </button>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setSelectedTask(null)}
          >
            <Plus size={16} />
            Нове завдання
          </button>
        </div>
      </div>

      <div className="card filters-bar">
        <div className="search-box">
          <Search size={16} />
          <input
            type="text"
            placeholder="Пошук за назвою або описом..."
            value={filters.q || ''}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value, page: 1 }))}
          />
        </div>

        <select
          value={filters.status || ''}
          onChange={(e) =>
            setFilters((f) => ({ ...f, status: e.target.value as TaskStatus | '', page: 1 }))
          }
        >
          <option value="">Усі статуси</option>
          <option value="todo">До виконання</option>
          <option value="in_progress">У роботі</option>
          <option value="done">Виконано</option>
        </select>

        <select
          value={filters.priority || ''}
          onChange={(e) =>
            setFilters((f) => ({
              ...f,
              priority: e.target.value as TaskPriority | '',
              page: 1,
            }))
          }
        >
          <option value="">Усі пріоритети</option>
          <option value="high">Високий</option>
          <option value="medium">Середній</option>
          <option value="low">Низький</option>
        </select>

        <select
          value={filters.assignee || ''}
          onChange={(e) => setFilters((f) => ({ ...f, assignee: e.target.value, page: 1 }))}
        >
          <option value="">Усі виконавці</option>
          {family?.members.map((m) => (
            <option key={m.userId} value={m.userId}>
              {m.displayName}
            </option>
          ))}
        </select>

        <select
          value={filters.label || ''}
          onChange={(e) => setFilters((f) => ({ ...f, label: e.target.value, page: 1 }))}
        >
          <option value="">Усі мітки</option>
          {labels.map((l) => (
            <option key={l.id} value={l.id}>
              {l.name}
            </option>
          ))}
        </select>

        <input
          type="date"
          title="Дедлайн від"
          value={filters.dueFrom || ''}
          onChange={(e) => setFilters((f) => ({ ...f, dueFrom: e.target.value, page: 1 }))}
        />
        <input
          type="date"
          title="Дедлайн до"
          value={filters.dueTo || ''}
          onChange={(e) => setFilters((f) => ({ ...f, dueTo: e.target.value, page: 1 }))}
        />
      </div>

      {loading ? (
        <div className="card">Завантаження завдань...</div>
      ) : tasks.length === 0 ? (
        <div className="card empty-state">Завдань за вибраними фільтрами не знайдено.</div>
      ) : (
        <div className="tasks-list">
          {tasks.map((t) => (
            <div
              key={t.id}
              className={`card task-card ${t.status === 'done' ? 'task-done' : ''}`}
              onClick={() => setSelectedTask(t)}
            >
              <div className="task-card-left">
                {t.status !== 'done' && (
                  <button
                    type="button"
                    className="icon-btn"
                    title="Позначити виконаним"
                    onClick={(e) => handleComplete(e, t)}
                  >
                    <CheckCircle2 size={20} />
                  </button>
                )}
                <div>
                  <div className="task-title-row">
                    <strong>{t.title}</strong>
                    {t.visibility === 'private' && (
                      <span title="Приватне завдання">
                        <Lock size={14} className="text-muted" />
                      </span>
                    )}
                  </div>
                  <div className="task-meta-row">
                    <span className={`badge badge-status-${t.status}`}>
                      {STATUS_LABELS[t.status]}
                    </span>
                    <span className={`badge badge-prio-${t.priority}`}>
                      {PRIORITY_LABELS[t.priority]}
                    </span>
                    <span>Виконавець: {memberName(t.assigneeId)}</span>
                    {t.dueAt && (
                      <span>Дедлайн: {new Date(t.dueAt).toLocaleString('uk-UA')}</span>
                    )}
                  </div>
                </div>
              </div>

              <div className="task-labels">
                {t.labels?.map((lbl) => (
                  <span
                    key={lbl.id}
                    className="label-chip"
                    style={{ backgroundColor: lbl.color }}
                  >
                    {lbl.name}
                  </span>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {totalPages > 1 && (
        <div className="pagination">
          <button
            type="button"
            className="btn btn-outline"
            disabled={(filters.page || 1) <= 1}
            onClick={() => setFilters((f) => ({ ...f, page: (f.page || 1) - 1 }))}
          >
            Назад
          </button>
          <span>
            Сторінка {filters.page || 1} з {totalPages}
          </span>
          <button
            type="button"
            className="btn btn-outline"
            disabled={(filters.page || 1) >= totalPages}
            onClick={() => setFilters((f) => ({ ...f, page: (f.page || 1) + 1 }))}
          >
            Далі
          </button>
        </div>
      )}

      {selectedTask !== undefined && (
        <TaskModal
          task={selectedTask}
          members={family?.members || []}
          labels={labels}
          onClose={() => setSelectedTask(undefined)}
          onSaved={() => {
            setSelectedTask(undefined);
            loadData();
          }}
        />
      )}

      {showLabelsModal && (
        <LabelsModal
          labels={labels}
          onClose={() => setShowLabelsModal(false)}
          onChanged={loadData}
        />
      )}
    </div>
  );
};
