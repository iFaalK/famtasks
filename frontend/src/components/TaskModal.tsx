import React, { useEffect, useState } from 'react';
import { Pencil, Send, Trash2, X } from 'lucide-react';
import { ApiError } from '../api/client';
import { collabApi } from '../api/collab';
import { tasksApi } from '../api/tasks';
import { useAuth } from '../context/AuthContext';
import { useRealtime } from '../context/RealtimeContext';
import { toLocalInput } from '../utils/datetime';
import type {
  Comment,
  FamilyMember,
  Label,
  Task,
  TaskPriority,
  TaskStatus,
  TaskVisibility,
} from '../api/types';

interface Props {
  task: Task | null;
  members: FamilyMember[];
  labels: Label[];
  onClose: () => void;
  onSaved: () => void;
}

export const TaskModal: React.FC<Props> = ({ task, members, labels, onClose, onSaved }) => {
  const { user } = useAuth();
  const { subscribe } = useRealtime();
  const isEdit = Boolean(task);

  const [title, setTitle] = useState(task?.title || '');
  const [description, setDescription] = useState(task?.description || '');
  const [status, setStatus] = useState<TaskStatus>(task?.status || 'todo');
  const [priority, setPriority] = useState<TaskPriority>(task?.priority || 'medium');
  const [visibility, setVisibility] = useState<TaskVisibility>(task?.visibility || 'family');
  const [assigneeId, setAssigneeId] = useState<string>(task?.assigneeId || '');
  const [dueAt, setDueAt] = useState<string>(task?.dueAt ? toLocalInput(task.dueAt) : '');
  const [selectedLabelIds, setSelectedLabelIds] = useState<string[]>(
    task?.labels?.map((l) => l.id) || []
  );
  const [version, setVersion] = useState<number>(task?.version ?? 1);
  const [conflictError, setConflictError] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const [comments, setComments] = useState<Comment[]>([]);
  const [commentBody, setCommentBody] = useState('');
  const [editingCommentId, setEditingCommentId] = useState<string | null>(null);
  const [editingCommentBody, setEditingCommentBody] = useState('');

  const canModifyTask =
    !task || user?.role === 'admin' || task.createdBy === user?.id || task.assigneeId === user?.id;
  const canDeleteTask =
    Boolean(task) && (user?.role === 'admin' || task?.createdBy === user?.id);

  const loadComments = async (taskId: string) => {
    try {
      const list = await collabApi.listComments(taskId);
      setComments(list);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    if (task) {
      loadComments(task.id);
    }
  }, [task]);

  useEffect(() => {
    if (!task) return;
    return subscribe((msg) => {
      if (msg.type === 'comment.added' || msg.type === 'comment.deleted') {
        const data = msg.data as { taskId?: string };
        if (data?.taskId === task.id) {
          loadComments(task.id);
        }
      }
    });
  }, [task, subscribe]);

  const toggleLabel = (id: string) => {
    setSelectedLabelIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setConflictError(false);
    setSaving(true);
    try {
      if (isEdit && task) {
        await tasksApi.update(task.id, {
          title: title.trim(),
          description: description.trim() || null,
          status,
          priority,
          visibility,
          dueAt: dueAt ? new Date(dueAt).toISOString() : null,
          labelIds: selectedLabelIds,
          version,
        });
        if (assigneeId !== (task.assigneeId || '')) {
          await tasksApi.assign(task.id, assigneeId || null);
        }
      } else {
        await tasksApi.create({
          title: title.trim(),
          description: description.trim() || undefined,
          priority,
          visibility,
          assigneeId: assigneeId || null,
          dueAt: dueAt ? new Date(dueAt).toISOString() : null,
          labelIds: selectedLabelIds,
        });
      }
      onSaved();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflictError(true);
        setError('Завдання було змінено іншим учасником. Оновіть дані перед збереженням.');
      } else {
        setError(err instanceof ApiError ? err.message : 'Помилка збереження');
      }
    } finally {
      setSaving(false);
    }
  };

  const handleReloadLatest = async () => {
    if (!task) return;
    const fresh = await tasksApi.getById(task.id);
    setTitle(fresh.title);
    setDescription(fresh.description || '');
    setStatus(fresh.status);
    setPriority(fresh.priority);
    setVisibility(fresh.visibility);
    setAssigneeId(fresh.assigneeId || '');
    setDueAt(fresh.dueAt ? toLocalInput(fresh.dueAt) : '');
    setSelectedLabelIds(fresh.labels?.map((l) => l.id) || []);
    setVersion(fresh.version);
    setConflictError(false);
    setError(null);
  };

  const handleDeleteTask = async () => {
    if (!task || !confirm('Видалити завдання?')) return;
    try {
      await tasksApi.remove(task.id);
      onSaved();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося видалити завдання');
    }
  };

  const handleAddComment = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!task || !commentBody.trim()) return;
    await collabApi.addComment(task.id, commentBody.trim());
    setCommentBody('');
    await loadComments(task.id);
  };

  const handleSaveComment = async (id: string) => {
    if (!editingCommentBody.trim()) return;
    await collabApi.updateComment(id, editingCommentBody.trim());
    setEditingCommentId(null);
    if (task) await loadComments(task.id);
  };

  const handleDeleteComment = async (id: string) => {
    await collabApi.deleteComment(id);
    if (task) await loadComments(task.id);
  };

  const memberName = (id: string) =>
    members.find((m) => m.userId === id)?.displayName || 'Учасник';

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal modal-lg" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>{isEdit ? 'Деталі завдання' : 'Нове завдання'}</h2>
          <div className="modal-actions">
            {canDeleteTask && (
              <button
                type="button"
                className="icon-btn text-danger"
                onClick={handleDeleteTask}
                title="Видалити завдання"
              >
                <Trash2 size={18} />
              </button>
            )}
            <button type="button" className="icon-btn" onClick={onClose}>
              <X size={18} />
            </button>
          </div>
        </div>

        {error && (
          <div className="alert alert-error">
            <span>{error}</span>
            {conflictError && (
              <button type="button" className="btn btn-outline" onClick={handleReloadLatest}>
                Завантажити актуальну версію
              </button>
            )}
          </div>
        )}

        <form onSubmit={handleSave} className="stack">
          <label className="field">
            <span>Назва</span>
            <input
              type="text"
              required
              disabled={!canModifyTask}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>

          <label className="field">
            <span>Опис</span>
            <textarea
              rows={3}
              disabled={!canModifyTask}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
          </label>

          <div className="grid-2">
            {isEdit && (
              <label className="field">
                <span>Статус</span>
                <select
                  disabled={!canModifyTask}
                  value={status}
                  onChange={(e) => setStatus(e.target.value as TaskStatus)}
                >
                  <option value="todo">До виконання</option>
                  <option value="in_progress">У роботі</option>
                  <option value="done">Виконано</option>
                </select>
              </label>
            )}

            <label className="field">
              <span>Пріоритет</span>
              <select
                disabled={!canModifyTask}
                value={priority}
                onChange={(e) => setPriority(e.target.value as TaskPriority)}
              >
                <option value="low">Низький</option>
                <option value="medium">Середній</option>
                <option value="high">Високий</option>
              </select>
            </label>

            <label className="field">
              <span>Виконавець</span>
              <select
                disabled={!canModifyTask}
                value={assigneeId}
                onChange={(e) => setAssigneeId(e.target.value)}
              >
                <option value="">Не призначено</option>
                {members.map((m) => (
                  <option key={m.userId} value={m.userId}>
                    {m.displayName}
                  </option>
                ))}
              </select>
            </label>

            <label className="field">
              <span>Дедлайн</span>
              <input
                type="datetime-local"
                disabled={!canModifyTask}
                value={dueAt}
                onChange={(e) => setDueAt(e.target.value)}
              />
            </label>

            <label className="field">
              <span>Видимість</span>
              <select
                disabled={!canModifyTask}
                value={visibility}
                onChange={(e) => setVisibility(e.target.value as TaskVisibility)}
              >
                <option value="family">Уся сім&apos;я</option>
                <option value="private">Тільки автор і виконавець</option>
              </select>
            </label>
          </div>

          {labels.length > 0 && (
            <div className="field">
              <span>Мітки</span>
              <div className="labels-picker">
                {labels.map((lbl) => {
                  const active = selectedLabelIds.includes(lbl.id);
                  return (
                    <button
                      type="button"
                      key={lbl.id}
                      disabled={!canModifyTask}
                      className={`label-chip selectable ${active ? 'selected' : ''}`}
                      style={{
                        backgroundColor: active ? lbl.color : 'transparent',
                        borderColor: lbl.color,
                        color: active ? '#fff' : lbl.color,
                      }}
                      onClick={() => toggleLabel(lbl.id)}
                    >
                      {lbl.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {canModifyTask && (
            <div className="modal-footer">
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? 'Збереження...' : 'Зберегти'}
              </button>
            </div>
          )}
        </form>

        {isEdit && task && (
          <div className="comments-section">
            <h3>Коментарі ({comments.length})</h3>
            <div className="comments-list">
              {comments.map((c) => (
                <div key={c.id} className="comment-item">
                  <div className="comment-meta">
                    <strong>{c.authorName || memberName(c.authorId)}</strong>
                    <span className="text-muted">
                      {new Date(c.createdAt).toLocaleString('uk-UA')}
                      {c.editedAt ? ' (ред.)' : ''}
                    </span>
                    {c.authorId === user?.id && (
                      <span className="comment-actions">
                        <button
                          type="button"
                          className="icon-btn"
                          onClick={() => {
                            setEditingCommentId(c.id);
                            setEditingCommentBody(c.body);
                          }}
                        >
                          <Pencil size={13} />
                        </button>
                        <button
                          type="button"
                          className="icon-btn text-danger"
                          onClick={() => handleDeleteComment(c.id)}
                        >
                          <Trash2 size={13} />
                        </button>
                      </span>
                    )}
                  </div>
                  {editingCommentId === c.id ? (
                    <div className="row-form">
                      <input
                        type="text"
                        value={editingCommentBody}
                        onChange={(e) => setEditingCommentBody(e.target.value)}
                      />
                      <button
                        type="button"
                        className="btn btn-primary"
                        onClick={() => handleSaveComment(c.id)}
                      >
                        OK
                      </button>
                    </div>
                  ) : (
                    <p>{c.body}</p>
                  )}
                </div>
              ))}
            </div>

            <form onSubmit={handleAddComment} className="row-form">
              <input
                type="text"
                placeholder="Написати коментар..."
                value={commentBody}
                onChange={(e) => setCommentBody(e.target.value)}
              />
              <button type="submit" className="btn btn-primary">
                <Send size={15} />
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  );
};
