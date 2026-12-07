const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface EventItem {
  id: string;
  name: string;
  description?: string;
  startDate: string;
  endDate: string;
  registrationOpensAt: string;
  registrationClosesAt: string;
  programSelectionOpensAt?: string;
  programSelectionClosesAt?: string;
  capacity?: number;
  maxGroupSize?: number;
  organizerUserIds?: string[];
  openRoles: string[];
  createdAt: string;
}

export async function getEvents(page = 1, pageSize = 20): Promise<{ items: EventItem[]; total: number; page: number; pageSize: number }> {
  const res = await fetch(`${API_URL}/events?page=${page}&pageSize=${pageSize}`);
  if (!res.ok) throw new Error('Failed to fetch events');
  return res.json();
}

export async function createEvent(eventData: any): Promise<EventItem> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(eventData),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Failed to create event');
  }
  return res.json();
}
