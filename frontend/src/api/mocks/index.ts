import type {
  ActivityItem,
  AnalyticsSummary,
  CalendarEvent,
  CalendarFeedResponse,
  Comment,
  Family,
  Label,
  MemberProductivity,
  PaginatedResponse,
  Task,
  TrendPoint,
  User,
} from '../types';

const nowIso = () => new Date().toISOString();

const mockUser: User = {
  id: 'u-1',
  email: 'alex@famtasks.app',
  displayName: 'Олександр',
  familyId: 'fam-1',
  role: 'admin',
  createdAt: nowIso(),
};

const mockFamily: Family = {
  id: 'fam-1',
  name: 'Сім’я Коваленків',
  createdBy: 'u-1',
  createdAt: nowIso(),
  members: [
    { userId: 'u-1', displayName: 'Олександр', email: 'alex@famtasks.app', role: 'admin', joinedAt: nowIso() },
    { userId: 'u-2', displayName: 'Олена', email: 'olena@famtasks.app', role: 'member', joinedAt: nowIso() },
  ],
};

let mockLabels: Label[] = [
  { id: 'lbl-1', familyId: 'fam-1', name: 'Покупки', color: '#6d28d9' },
  { id: 'lbl-2', familyId: 'fam-1', name: 'Дім', color: '#059669' },
];

let mockTasks: Task[] = [
  {
    id: 't-1',
    familyId: 'fam-1',
    title: 'Купити продукти на тиждень',
    description: 'Молоко, хліб, овочі, кава',
    status: 'todo',
    priority: 'high',
    dueAt: new Date(Date.now() + 86400_000).toISOString(),
    assigneeId: 'u-1',
    createdBy: 'u-1',
    visibility: 'family',
    version: 1,
    completedAt: null,
    createdAt: nowIso(),
    updatedAt: nowIso(),
    labels: [mockLabels[0]],
  },
  {
    id: 't-2',
    familyId: 'fam-1',
    title: 'Записатися до стоматолога',
    description: null,
    status: 'in_progress',
    priority: 'medium',
    dueAt: new Date(Date.now() + 3 * 86400_000).toISOString(),
    assigneeId: 'u-2',
    createdBy: 'u-2',
    visibility: 'family',
    version: 1,
    completedAt: null,
    createdAt: nowIso(),
    updatedAt: nowIso(),
    labels: [],
  },
];

let mockComments: Comment[] = [
  {
    id: 'c-1',
    taskId: 't-1',
    familyId: 'fam-1',
    authorId: 'u-2',
    authorName: 'Олена',
    body: 'Візьми ще, будь ласка, сир!',
    createdAt: nowIso(),
    editedAt: null,
  },
];

let mockEvents: CalendarEvent[] = [
  {
    id: 'ev-1',
    familyId: 'fam-1',
    title: 'Сімейна вечеря',
    description: 'Збираємося о 19:00',
    startsAt: new Date(Date.now() + 2 * 86400_000).toISOString(),
    endsAt: new Date(Date.now() + 2 * 86400_000 + 7200_000).toISOString(),
    allDay: false,
    createdBy: 'u-1',
    taskId: null,
  },
];

const mockActivity: ActivityItem[] = [
  {
    id: 'act-1',
    familyId: 'fam-1',
    actorId: 'u-1',
    actorName: 'Олександр',
    action: 'створив завдання',
    taskId: 't-1',
    taskTitle: 'Купити продукти на тиждень',
    occurredAt: nowIso(),
  },
];

export async function handleMockRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const body = options.body && typeof options.body === 'string' ? JSON.parse(options.body) : {};
  const [cleanPath, queryString = ''] = path.split('?');
  const qs = new URLSearchParams(queryString);

  // Auth & Users
  if (cleanPath === '/api/users/auth/login' || cleanPath === '/api/users/auth/register') {
    return { accessToken: 'mock-jwt-token', user: mockUser } as T;
  }
  if (cleanPath === '/api/users/auth/refresh') {
    return { accessToken: 'mock-jwt-token' } as T;
  }
  if (cleanPath === '/api/users/auth/logout') {
    return undefined as T;
  }
  if (cleanPath === '/api/users/me') {
    return mockUser as T;
  }
  if (cleanPath === '/api/users/families/me') {
    return mockFamily as T;
  }
  if (cleanPath === '/api/users/families/me/invitations' && method === 'POST') {
    return {
      token: 'mock-invite-48h',
      inviteUrl: `${window.location.origin}/invite/mock-invite-48h`,
      expiresAt: new Date(Date.now() + 48 * 3600_000).toISOString(),
    } as T;
  }

  // Labels
  if (cleanPath === '/api/tasks/labels') {
    if (method === 'GET') return mockLabels as T;
    if (method === 'POST') {
      const lbl: Label = { id: `lbl-${Date.now()}`, familyId: 'fam-1', name: body.name, color: body.color };
      mockLabels = [...mockLabels, lbl];
      return lbl as T;
    }
  }
  if (cleanPath.startsWith('/api/tasks/labels/') && method === 'DELETE') {
    const id = cleanPath.split('/').pop();
    mockLabels = mockLabels.filter((l) => l.id !== id);
    return undefined as T;
  }

  // Tasks
  if (cleanPath === '/api/tasks') {
    if (method === 'GET') {
      const q = (qs.get('q') || '').toLowerCase();
      const status = qs.get('status') || '';
      const priority = qs.get('priority') || '';
      const filtered = mockTasks.filter((t) => {
        if (q && !t.title.toLowerCase().includes(q) && !(t.description || '').toLowerCase().includes(q)) return false;
        if (status && t.status !== status) return false;
        if (priority && t.priority !== priority) return false;
        return true;
      });
      const res: PaginatedResponse<Task> = {
        items: filtered,
        total: filtered.length,
        page: 1,
        limit: 20,
        totalPages: 1,
      };
      return res as T;
    }
    if (method === 'POST') {
      const created: Task = {
        id: `t-${Date.now()}`,
        familyId: 'fam-1',
        title: body.title,
        description: body.description || null,
        status: 'todo',
        priority: body.priority || 'medium',
        dueAt: body.dueAt || null,
        assigneeId: body.assigneeId || null,
        createdBy: mockUser.id,
        visibility: body.visibility || 'family',
        version: 1,
        completedAt: null,
        createdAt: nowIso(),
        updatedAt: nowIso(),
        labels: mockLabels.filter((l) => (body.labelIds || []).includes(l.id)),
      };
      mockTasks = [created, ...mockTasks];
      return created as T;
    }
  }

  if (cleanPath.startsWith('/api/tasks/')) {
    const parts = cleanPath.split('/');
    const id = parts[3];
    const action = parts[4];
    if (action === 'complete' && method === 'POST') {
      mockTasks = mockTasks.map((t) =>
        t.id === id ? { ...t, status: 'done', completedAt: nowIso(), version: t.version + 1 } : t
      );
      return mockTasks.find((t) => t.id === id) as T;
    }
    if (action === 'assign' && method === 'POST') {
      mockTasks = mockTasks.map((t) =>
        t.id === id ? { ...t, assigneeId: body.assigneeId, version: t.version + 1 } : t
      );
      return mockTasks.find((t) => t.id === id) as T;
    }
    if (method === 'GET') return mockTasks.find((t) => t.id === id) as T;
    if (method === 'PATCH') {
      mockTasks = mockTasks.map((t) =>
        t.id === id
          ? {
              ...t,
              ...body,
              labels: body.labelIds ? mockLabels.filter((l) => body.labelIds.includes(l.id)) : t.labels,
              version: t.version + 1,
              updatedAt: nowIso(),
            }
          : t
      );
      return mockTasks.find((t) => t.id === id) as T;
    }
    if (method === 'DELETE') {
      mockTasks = mockTasks.filter((t) => t.id !== id);
      return undefined as T;
    }
  }

  // Collab
  if (cleanPath === '/api/collab/comments') {
    if (method === 'GET') {
      const taskId = qs.get('taskId');
      return mockComments.filter((c) => c.taskId === taskId) as T;
    }
    if (method === 'POST') {
      const c: Comment = {
        id: `c-${Date.now()}`,
        taskId: body.taskId,
        familyId: 'fam-1',
        authorId: mockUser.id,
        authorName: mockUser.displayName,
        body: body.body,
        createdAt: nowIso(),
        editedAt: null,
      };
      mockComments = [...mockComments, c];
      return c as T;
    }
  }
  if (cleanPath.startsWith('/api/collab/comments/') && method === 'DELETE') {
    const id = cleanPath.split('/').pop();
    mockComments = mockComments.filter((c) => c.id !== id);
    return undefined as T;
  }
  if (cleanPath === '/api/collab/activity') {
    return { items: mockActivity, total: mockActivity.length, page: 1, limit: 20, totalPages: 1 } as T;
  }

  // Calendar
  if (cleanPath === '/api/calendar') {
    const feed: CalendarFeedResponse = {
      events: mockEvents,
      deadlines: mockTasks
        .filter((t) => t.dueAt)
        .map((t) => ({
          taskId: t.id,
          title: t.title,
          dueAt: t.dueAt!,
          assigneeId: t.assigneeId,
          status: t.status,
        })),
    };
    return feed as T;
  }
  if (cleanPath === '/api/calendar/events' && method === 'POST') {
    const ev: CalendarEvent = { id: `ev-${Date.now()}`, familyId: 'fam-1', createdBy: 'u-1', taskId: null, ...body };
    mockEvents = [...mockEvents, ev];
    return ev as T;
  }
  if (cleanPath === '/api/calendar/ical-token' && method === 'POST') {
    return { token: 'mock-ical-token', icalUrl: `${window.location.origin}/api/calendar/ical/mock-ical-token.ics` } as T;
  }

  // Analytics
  if (cleanPath === '/api/analytics/summary') {
    const sum: AnalyticsSummary = { createdCount: 14, completedCount: 10, overdueCount: 1, avgCompletionHours: 12.5 };
    return sum as T;
  }
  if (cleanPath === '/api/analytics/members') {
    const mem: MemberProductivity[] = [
      { userId: 'u-1', displayName: 'Олександр', completedCount: 6, onTimeRate: 0.9, byPriority: { low: 1, medium: 3, high: 2 } },
      { userId: 'u-2', displayName: 'Олена', completedCount: 4, onTimeRate: 1.0, byPriority: { low: 1, medium: 2, high: 1 } },
    ];
    return mem as T;
  }
  if (cleanPath === '/api/analytics/trend') {
    const tr: TrendPoint[] = [
      { period: 'Тиждень 1', createdCount: 5, completedCount: 4 },
      { period: 'Тиждень 2', createdCount: 9, completedCount: 6 },
    ];
    return tr as T;
  }

  return {} as T;
}
