import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { authApi } from '../api/auth';
import { setAccessToken } from '../api/client';
import { familiesApi } from '../api/families';
import type { Family, User } from '../api/types';

interface AuthContextValue {
  user: User | null;
  family: Family | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, displayName: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  refreshFamily: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<User | null>(null);
  const [family, setFamily] = useState<Family | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshFamily = useCallback(async () => {
    try {
      const fam = await familiesApi.getMyFamily();
      setFamily(fam);
    } catch {
      setFamily(null);
    }
  }, []);

  const refreshProfile = useCallback(async () => {
    try {
      const me = await authApi.getMe();
      setUser(me);
      if (me.familyId) {
        await refreshFamily();
      } else {
        setFamily(null);
      }
    } catch {
      setUser(null);
      setFamily(null);
    }
  }, [refreshFamily]);

  useEffect(() => {
    (async () => {
      try {
        const res = await authApi.refresh();
        if (res.accessToken) {
          setAccessToken(res.accessToken);
          await refreshProfile();
        }
      } catch {
        setAccessToken(null);
      } finally {
        setLoading(false);
      }
    })();
  }, [refreshProfile]);

  const login = async (email: string, password: string) => {
    const res = await authApi.login({ email, password });
    setAccessToken(res.accessToken);
    setUser(res.user);
    if (res.user.familyId) {
      await refreshFamily();
    }
  };

  const register = async (email: string, password: string, displayName: string) => {
    const res = await authApi.register({ email, password, displayName });
    setAccessToken(res.accessToken);
    setUser(res.user);
  };

  const logout = async () => {
    try {
      await authApi.logout();
    } finally {
      setAccessToken(null);
      setUser(null);
      setFamily(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        family,
        loading,
        login,
        register,
        logout,
        refreshProfile,
        refreshFamily,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
