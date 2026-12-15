import React, { useCallback, useEffect, useState } from 'react';
import FullCalendar from '@fullcalendar/react';
import dayGridPlugin from '@fullcalendar/daygrid';
import timeGridPlugin from '@fullcalendar/timegrid';
import interactionPlugin from '@fullcalendar/interaction';
import type { DateSelectArg, DatesSetArg, EventClickArg } from '@fullcalendar/core';
import { Copy, Link2, Plus, RefreshCw, Trash2, X } from 'lucide-react';
import { calendarApi } from '../api/calendar';
import { useRealtime } from '../context/RealtimeContext';
import type { CalendarEvent, TaskDeadline } from '../api/types';

export const CalendarPage: React.FC = () => {
  const { subscribe } = useRealtime();
  const [range, setRange] = useState<{ from: string; to: string }>({
    from: new Date(new Date().setDate(1)).toISOString(),
    to: new Date(new Date().setMonth(new Date().getMonth() + 1)).toISOString(),
  });
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [deadlines, setDeadlines] = useState<TaskDeadline[]>([]);
  const [icalUrl, setIcalUrl] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editingEvent, setEditingEvent] = useState<CalendarEvent | null>(null);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [startsAt, setStartsAt] = useState('');
  const [endsAt, setEndsAt] = useState('');
  const [allDay, setAllDay] = useState(false);

  const loadFeed = useCallback(async () => {
    const data = await calendarApi.getRange(range.from, range.to);
    setEvents(data.events || []);
    setDeadlines(data.deadlines || []);
  }, [range]);

  useEffect(() => {
    loadFeed();
  }, [loadFeed]);

  useEffect(() => {
    return subscribe((msg) => {
      if (msg.type.startsWith('calendar.') || msg.type.startsWith('task.')) {
        loadFeed();
      }
    });
  }, [subscribe, loadFeed]);

  const handleDatesSet = (arg: DatesSetArg) => {
    setRange({ from: arg.start.toISOString(), to: arg.end.toISOString() });
  };

  const openCreateModal = (selectInfo?: DateSelectArg) => {
    setEditingEvent(null);
    setTitle('');
    setDescription('');
    setAllDay(selectInfo?.allDay ?? false);
    setStartsAt(selectInfo ? selectInfo.startStr.slice(0, 16) : '');
    setEndsAt(selectInfo ? selectInfo.endStr.slice(0, 16) : '');
    setModalOpen(true);
  };

  const handleEventClick = (info: EventClickArg) => {
    const kind = info.event.extendedProps?.kind;
    if (kind !== 'event') return;
    const found = events.find((ev) => ev.id === info.event.id);
    if (!found) return;
    setEditingEvent(found);
    setTitle(found.title);
    setDescription(found.description || '');
    setAllDay(found.allDay);
    setStartsAt(found.startsAt.slice(0, 16));
    setEndsAt(found.endsAt.slice(0, 16));
    setModalOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = {
      title: title.trim(),
      description: description.trim() || undefined,
      startsAt: new Date(startsAt).toISOString(),
      endsAt: new Date(endsAt || startsAt).toISOString(),
      allDay,
    };
    if (editingEvent) {
      await calendarApi.updateEvent(editingEvent.id, payload);
    } else {
      await calendarApi.createEvent(payload);
    }
    setModalOpen(false);
    loadFeed();
  };

  const handleDelete = async () => {
    if (!editingEvent || !confirm('Видалити подію?')) return;
    await calendarApi.deleteEvent(editingEvent.id);
    setModalOpen(false);
    loadFeed();
  };

  const handleIssueIcal = async () => {
    const res = await calendarApi.issueIcalToken();
    const full = res.icalUrl.startsWith('http')
      ? res.icalUrl
      : `${window.location.origin}/api/calendar/ical/${res.token}.ics`;
    setIcalUrl(full);
  };

  const handleCopyIcal = async () => {
    if (!icalUrl) return;
    await navigator.clipboard.writeText(icalUrl);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const calendarItems = [
    ...events.map((ev) => ({
      id: ev.id,
      title: ev.title,
      start: ev.startsAt,
      end: ev.endsAt,
      allDay: ev.allDay,
      backgroundColor: '#6d28d9',
      borderColor: '#6d28d9',
      extendedProps: { kind: 'event' },
    })),
    ...deadlines.map((d) => ({
      id: `task-${d.taskId}`,
      title: `Дедлайн: ${d.title}`,
      start: d.dueAt,
      backgroundColor: d.status === 'done' ? '#10b981' : '#f59e0b',
      borderColor: d.status === 'done' ? '#10b981' : '#f59e0b',
      extendedProps: { kind: 'deadline' },
    })),
  ];

  return (
    <div className="page">
      <div className="page-header">
        <div>
          <h1>Календар сім&apos;ї</h1>
          <p className="text-muted">Сімейні події, дедлайни завдань та iCal-підписка</p>
        </div>
        <div className="header-actions">
          <button type="button" className="btn btn-outline" onClick={handleIssueIcal}>
            {icalUrl ? <RefreshCw size={16} /> : <Link2 size={16} />}
            {icalUrl ? 'Перевипустити iCal' : 'Експорт в iCal'}
          </button>
          <button type="button" className="btn btn-primary" onClick={() => openCreateModal()}>
            <Plus size={16} />
            Нова подія
          </button>
        </div>
      </div>

      {icalUrl && (
        <div className="card invite-box">
          <strong>Підписка iCal (Google Calendar / Apple Calendar / Outlook):</strong>
          <div className="invite-link-row">
            <code>{icalUrl}</code>
            <button type="button" className="btn btn-outline" onClick={handleCopyIcal}>
              <Copy size={15} />
              {copied ? 'Скопійовано' : 'Копіювати'}
            </button>
          </div>
        </div>
      )}

      <div className="card calendar-wrapper">
        <FullCalendar
          plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
          initialView="dayGridMonth"
          headerToolbar={{
            left: 'prev,next today',
            center: 'title',
            right: 'dayGridMonth,timeGridWeek',
          }}
          locale="uk"
          selectable
          events={calendarItems}
          datesSet={handleDatesSet}
          select={openCreateModal}
          eventClick={handleEventClick}
          height="auto"
        />
      </div>

      {modalOpen && (
        <div className="modal-backdrop" onClick={() => setModalOpen(false)}>
          <div className="modal" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>{editingEvent ? 'Редагувати подію' : 'Нова сімейна подія'}</h2>
              <div className="modal-actions">
                {editingEvent && (
                  <button type="button" className="icon-btn text-danger" onClick={handleDelete}>
                    <Trash2 size={18} />
                  </button>
                )}
                <button type="button" className="icon-btn" onClick={() => setModalOpen(false)}>
                  <X size={18} />
                </button>
              </div>
            </div>

            <form onSubmit={handleSave} className="stack">
              <label className="field">
                <span>Назва</span>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <label className="field">
                <span>Опис</span>
                <textarea
                  rows={2}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>
              <label className="checkbox-row">
                <input
                  type="checkbox"
                  checked={allDay}
                  onChange={(e) => setAllDay(e.target.checked)}
                />
                <span>Весь день</span>
              </label>
              <div className="grid-2">
                <label className="field">
                  <span>Початок</span>
                  <input
                    type="datetime-local"
                    required
                    value={startsAt}
                    onChange={(e) => setStartsAt(e.target.value)}
                  />
                </label>
                <label className="field">
                  <span>Кінець</span>
                  <input
                    type="datetime-local"
                    required
                    value={endsAt}
                    onChange={(e) => setEndsAt(e.target.value)}
                  />
                </label>
              </div>
              <div className="modal-footer">
                <button type="submit" className="btn btn-primary">
                  Зберегти
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
