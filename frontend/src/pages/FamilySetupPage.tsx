import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ApiError, setAccessToken } from '../api/client';
import { familiesApi } from '../api/families';
import { useAuth } from '../context/AuthContext';

export const FamilySetupPage: React.FC = () => {
  const { refreshProfile, logout } = useAuth();
  const navigate = useNavigate();
  const [familyName, setFamilyName] = useState('');
  const [inviteToken, setInviteToken] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await familiesApi.createFamily(familyName.trim());
      if (res.accessToken) setAccessToken(res.accessToken);
      await refreshProfile();
      navigate('/tasks');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Не вдалося створити сім’ю');
    } finally {
      setLoading(false);
    }
  };

  const handleJoin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const raw = inviteToken.trim();
      const token = raw.includes('/') ? raw.split('/').pop() || raw : raw;
      const res = await familiesApi.acceptInvitation(token);
      if (res.accessToken) setAccessToken(res.accessToken);
      await refreshProfile();
      navigate('/tasks');
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Недійсне або прострочене запрошення');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-container">
      <div className="auth-card">
        <h1>Налаштування сім&apos;ї</h1>
        <p className="text-muted">Створіть нову сім&apos;ю або приєднайтесь за посиланням</p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleCreate} className="stack">
          <label className="field">
            <span>Назва нової сім&apos;ї</span>
            <input
              type="text"
              required
              value={familyName}
              onChange={(e) => setFamilyName(e.target.value)}
              placeholder="Наприклад, Сім'я Коваленків"
            />
          </label>
          <button type="submit" className="btn btn-primary" disabled={loading}>
            Створити сім&apos;ю (я буду адміном)
          </button>
        </form>

        <div className="divider">або</div>

        <form onSubmit={handleJoin} className="stack">
          <label className="field">
            <span>Токен або посилання запрошення</span>
            <input
              type="text"
              required
              value={inviteToken}
              onChange={(e) => setInviteToken(e.target.value)}
              placeholder="Вставте токен запрошення"
            />
          </label>
          <button type="submit" className="btn btn-outline" disabled={loading}>
            Приєднатися до сім&apos;ї
          </button>
        </form>

        <button type="button" className="btn btn-ghost full-width" onClick={logout}>
          Вийти з акаунту
        </button>
      </div>
    </div>
  );
};
