import React, { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ApiError, setAccessToken } from '../api/client';
import { familiesApi } from '../api/families';
import { useAuth } from '../context/AuthContext';

export const InviteAcceptPage: React.FC = () => {
  const { token } = useParams<{ token: string }>();
  const { user, refreshProfile } = useAuth();
  const navigate = useNavigate();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    if (!user) {
      navigate('/login');
      return;
    }

    (async () => {
      try {
        const res = await familiesApi.acceptInvitation(token);
        if (res.accessToken) setAccessToken(res.accessToken);
        await refreshProfile();
        navigate('/tasks');
      } catch (err) {
        setError(err instanceof ApiError ? err.message : 'Не вдалося прийняти запрошення');
      }
    })();
  }, [token, user, navigate, refreshProfile]);

  return (
    <div className="auth-container">
      <div className="auth-card">
        <h1>Прийняття запрошення</h1>
        {error ? (
          <div className="alert alert-error">{error}</div>
        ) : (
          <p className="text-muted">Приєднуємо вас до сім&apos;ї...</p>
        )}
      </div>
    </div>
  );
};
