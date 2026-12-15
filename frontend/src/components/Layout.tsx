import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import {
  Activity,
  BarChart3,
  CalendarDays,
  CheckSquare,
  LogOut,
  Users,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { useRealtime } from '../context/RealtimeContext';

export const Layout: React.FC = () => {
  const { user, family, logout } = useAuth();
  const { connected, onlineUserIds } = useRealtime();

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <CheckSquare size={22} />
          <span>FamTasks</span>
        </div>

        {family && (
          <div className="family-pill">
            <div className="family-pill-name">{family.name}</div>
            <div className="family-pill-meta">
              {user?.role === 'admin' ? 'Адміністратор' : 'Учасник'}
            </div>
          </div>
        )}

        <nav className="sidebar-nav">
          <NavLink to="/tasks" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <CheckSquare size={18} />
            <span>Завдання</span>
          </NavLink>
          <NavLink to="/calendar" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <CalendarDays size={18} />
            <span>Календар</span>
          </NavLink>
          <NavLink to="/analytics" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <BarChart3 size={18} />
            <span>Аналітика</span>
          </NavLink>
          <NavLink to="/activity" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <Activity size={18} />
            <span>Стрічка активності</span>
          </NavLink>
          <NavLink to="/family" className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}>
            <Users size={18} />
            <span>Сім&apos;я</span>
          </NavLink>
        </nav>

        <div className="sidebar-footer">
          <div className="online-status">
            {connected ? <Wifi size={15} className="text-green" /> : <WifiOff size={15} className="text-muted" />}
            <span>
              {connected ? `Онлайн: ${onlineUserIds.length || 1}` : 'Офлайн'}
            </span>
          </div>
          <div className="user-row">
            <span className="user-name">{user?.displayName}</span>
            <button type="button" className="icon-btn" onClick={logout} title="Вийти">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <Outlet />
      </main>
    </div>
  );
};
