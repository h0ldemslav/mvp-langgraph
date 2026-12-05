const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface EventItem {
  id: string;
  name: string;
  description?: string;
  startDate: string;
  endDate: string;
  registrationStartsAt: string;
  registrationEndsAt: string;
  programSelectionStartsAt?: string;
  programSelectionEndsAt?: string;
  maxCapacity?: number;
  maxGroupSize?: number;
  mainOrganizerUserId?: string;
  allowedRoles: string[];
  createdAt: string;
}

export async function getEvents(page = 1, pageSize = 20): Promise<{ items: EventItem[]; total: number; page: number; pageSize: number }> {
  const res = await fetch(`${API_URL}/events?page=${page}&pageSize=${pageSize}`);
  if (!res.ok) throw new Error('Failed to fetch events');
  return res.json();
}
