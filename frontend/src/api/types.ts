export type Role = 'admin' | 'member';
export type TaskStatus = 'todo' | 'in_progress' | 'done';
export type TaskPriority = 'low' | 'medium' | 'high';
export type TaskVisibility = 'family' | 'private';

export interface User {
  id: string;
  email: string;
  displayName: string;
  familyId: string | null;
  role: Role | null;
  createdAt?: string;
}

export interface FamilyMember {
  userId: string;
  displayName: string;
  email?: string;
  role: Role;
  joinedAt: string;
}

export interface Family {
  id: string;
  name: string;
  createdBy: string;
  createdAt: string;
  members: FamilyMember[];
}

export interface InvitationResponse {
  token: string;
  inviteUrl: string;
  expiresAt: string;
}

export interface Label {
  id: string;
  familyId: string;
  name: string;
  color: string;
}

export interface Task {
  id: string;
  familyId: string;
  title: string;
  description: string | null;
  status: TaskStatus;
  priority: TaskPriority;
  dueAt: string | null;
  assigneeId: string | null;
  createdBy: string;
  visibility: TaskVisibility;
  version: number;
  completedAt: string | null;
  createdAt: string;
  updatedAt: string;
  labels?: Label[];
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  limit: number;
  totalPages: number;
}

export interface Comment {
  id: string;
  taskId: string;
  familyId: string;
  authorId: string;
  authorName?: string;
  body: string;
  createdAt: string;
  editedAt: string | null;
}

export interface ActivityItem {
  id: string;
  familyId: string;
  actorId: string;
  actorName?: string;
  action: string;
  taskId: string | null;
  taskTitle: string | null;
  details?: Record<string, unknown>;
  occurredAt: string;
}

export interface CalendarEvent {
  id: string;
  familyId: string;
  title: string;
  description: string | null;
  startsAt: string;
  endsAt: string;
  allDay: boolean;
  createdBy: string;
  taskId: string | null;
  participantIds?: string[];
}

export interface TaskDeadline {
  taskId: string;
  title: string;
  dueAt: string;
  assigneeId: string | null;
  status: TaskStatus;
}

export interface CalendarFeedResponse {
  events: CalendarEvent[];
  deadlines: TaskDeadline[];
}

export interface AnalyticsSummary {
  createdCount: number;
  completedCount: number;
  overdueCount: number;
  avgCompletionHours: number;
}

export interface MemberProductivity {
  userId: string;
  displayName: string;
  completedCount: number;
  onTimeRate: number;
  byPriority: Record<TaskPriority, number>;
}

export interface TrendPoint {
  period: string;
  createdCount: number;
  completedCount: number;
}

export interface WsMessage<T = unknown> {
  type: string;
  data: T;
}
