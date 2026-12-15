import React, { createContext, useContext, useEffect, useRef, useState } from 'react';
import { getAccessToken, USE_MOCKS } from '../api/client';
import type { WsMessage } from '../api/types';
import { useAuth } from './AuthContext';

type EventListener = (msg: WsMessage) => void;

interface RealtimeContextValue {
  connected: boolean;
  onlineUserIds: string[];
  subscribe: (listener: EventListener) => () => void;
}

const RealtimeContext = createContext<RealtimeContextValue>({
  connected: false,
  onlineUserIds: [],
  subscribe: () => () => {},
});

export const RealtimeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { user } = useAuth();
  const [connected, setConnected] = useState(false);
  const [onlineUserIds, setOnlineUserIds] = useState<string[]>([]);
  const listenersRef = useRef<Set<EventListener>>(new Set());

  useEffect(() => {
    const token = getAccessToken();
    if (!user?.familyId || !token) {
      setConnected(false);
      setOnlineUserIds([]);
      return;
    }

    if (USE_MOCKS) {
      setConnected(true);
      setOnlineUserIds([user.id]);
      return;
    }

    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let closedByUser = false;

    const connect = () => {
      const base =
        import.meta.env.VITE_WS_URL ||
        window.location.origin.replace(/^http/, 'ws');
      // Read the token on every attempt: the access token is refreshed while the socket lives.
      const currentToken = getAccessToken() ?? token;
      ws = new WebSocket(`${base}/ws?token=${encodeURIComponent(currentToken)}`);

      ws.onopen = () => {
        setConnected(true);
      };

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data) as WsMessage;
          if (msg.type === 'ping') {
            ws?.send(JSON.stringify({ type: 'pong' }));
            return;
          }
          if (msg.type === 'presence' && Array.isArray(msg.data)) {
            setOnlineUserIds(msg.data as string[]);
          }
          listenersRef.current.forEach((fn) => fn(msg));
        } catch {
          // ignore malformed messages
        }
      };

      ws.onclose = () => {
        setConnected(false);
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connect, 3000);
        }
      };
    };

    connect();

    return () => {
      closedByUser = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      ws?.close();
      setConnected(false);
    };
  }, [user?.id, user?.familyId]);

  const subscribe = (listener: EventListener) => {
    listenersRef.current.add(listener);
    return () => {
      listenersRef.current.delete(listener);
    };
  };

  return (
    <RealtimeContext.Provider value={{ connected, onlineUserIds, subscribe }}>
      {children}
    </RealtimeContext.Provider>
  );
};

export function useRealtime(): RealtimeContextValue {
  return useContext(RealtimeContext);
}
