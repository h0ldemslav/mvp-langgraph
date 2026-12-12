const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface ProgramItem {
  id: string;
  eventId: string;
  name: string;
  description?: string;
  startsAt: string;
  endsAt: string;
  location: string;
  capacity: number;
  signedUpCount: number;
  freeSpots: number;
  fillRate: number;
  availableForRoles: string[];
  isSignedUp?: boolean;
}

export async function getPrograms(eventId: string): Promise<{ items: ProgramItem[] }> {
  const token = localStorage.getItem('junak_token');
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;

  const res = await fetch(`${API_URL}/events/${eventId}/programs`, { headers });
  if (!res.ok) throw new Error('Nepodařilo se načíst programy');
  return res.json();
}

export async function signupProgram(eventId: string, programId: string): Promise<any> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/programs/${programId}/signups`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error: any = new Error(err.detail || 'Přihlášení na program se nezdařilo');
    error.status = res.status;
    error.code = err.code;
    error.conflictingProgramId = err.conflictingProgramId;
    throw error;
  }
  return res.json();
}

export async function unsignupProgram(eventId: string, programId: string): Promise<void> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/programs/${programId}/signups/me`, {
    method: 'DELETE',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error: any = new Error(err.detail || 'Odhlášení se nezdařilo');
    error.status = res.status;
    error.code = err.code;
    throw error;
  }
}

export async function getMySchedule(eventId: string): Promise<{ items: any[] }> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/registrations/me/schedule`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) throw new Error('Nepodařilo se načíst harmonogram');
  return res.json();
}
