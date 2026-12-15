import React, { useState } from 'react';
import { Copy, Shield, Trash2, UserPlus } from 'lucide-react';
import { ApiError } from '../api/client';
import { familiesApi } from '../api/families';
import { useAuth } from '../context/AuthContext';
import { useRealtime } from '../context/RealtimeContext';
import type { Role } from '../api/types';

export const FamilyPage: React.FC = () => {
  const { user, family, refreshFamily } = useAuth();
  const { onlineUserIds } = useRealtime();
  const [inviteUrl, setInviteUrl] = useState<string | null>(null);
  const [inviteExpires, setInviteExpires] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const isAdmin = user?.role === 'admin';

  const handleInvite = async () => {
    setError(null);
    try {
      const res = await familiesApi.createInvitation();
      const fullUrl = res.inviteUrl.startsWith('http')
        ? res.inviteUrl
        : `${window.location.origin}/invite/${res.token}`;
      setInviteUrl(fullUrl);
      setInviteExpires(res.expiresAt);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Помилка створення запрошення');
    }
  };

  const handleCopy = async () => {
    if (!inviteUrl) return;
    await navigator.clipboard.writeText(inviteUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRoleChange = async (userId: string, role: Role) => {
    setError(null);
    try {
      await familiesApi.changeMemberRole(userId, role);
      await refreshFamily();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося змінити роль');
    }
  };

  const handleRemove = async (userId: string) => {
    if (!confirm('Видалити учасника із сім’ї?')) return;
    setError(null);
    try {
      await familiesApi.removeMember(userId);
      await refreshFamily();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося видалити учасника');
    }
  };

  if (!family) return null;

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Сім&apos;я: {family.name}</h1>
          <p className="text-muted">Учасники, ролі та запрошення (термін дії посилання — 48 годин)</p>
        </div>
        {isAdmin && (
          <button type="button" className="btn btn-primary" onClick={handleInvite}>
            <UserPlus size={16} />
            Запросити учасника
          </button>
        )}
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      {inviteUrl && (
        <div className="card invite-box">
          <div>
            <strong>Одноразове посилання-запрошення:</strong>
            <div className="invite-link-row">
              <code>{inviteUrl}</code>
              <button type="button" className="btn btn-outline" onClick={handleCopy}>
                <Copy size={15} />
                {copied ? 'Скопійовано' : 'Копіювати'}
              </button>
            </div>
            {inviteExpires && (
              <small className="text-muted">
                Дійсне до: {new Date(inviteExpires).toLocaleString('uk-UA')}
              </small>
            )}
          </div>
        </div>
      )}

      <div className="card">
        <table className="table">
          <thead>
            <tr>
              <th>Учасник</th>
              <th>Статус</th>
              <th>Роль</th>
              <th>Приєднався</th>
              {isAdmin && <th />}
            </tr>
          </thead>
          <tbody>
            {family.members.map((m) => {
              const isOnline = onlineUserIds.includes(m.userId);
              const isSelf = m.userId === user?.id;
              return (
                <tr key={m.userId}>
                  <td>
                    <div className="member-cell">
                      <strong>{m.displayName}</strong>
                      {m.email && <span className="text-muted">{m.email}</span>}
                    </div>
                  </td>
                  <td>
                    <span className={`badge ${isOnline ? 'badge-green' : 'badge-gray'}`}>
                      {isOnline ? 'Онлайн' : 'Офлайн'}
                    </span>
                  </td>
                  <td>
                    {isAdmin && !isSelf ? (
                      <select
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.userId, e.target.value as Role)}
                      >
                        <option value="member">Учасник</option>
                        <option value="admin">Адміністратор</option>
                      </select>
                    ) : (
                      <span className="badge badge-purple">
                        <Shield size={12} /> {m.role === 'admin' ? 'Адмін' : 'Учасник'}
                      </span>
                    )}
                  </td>
                  <td>{new Date(m.joinedAt).toLocaleDateString('uk-UA')}</td>
                  {isAdmin && (
                    <td className="text-right">
                      {!isSelf && (
                        <button
                          type="button"
                          className="icon-btn text-danger"
                          onClick={() => handleRemove(m.userId)}
                          title="Видалити учасника"
                        >
                          <Trash2 size={16} />
                        </button>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
};
