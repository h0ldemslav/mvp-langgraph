const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface GroupMember {
  registrationId: string;
  code: string;
  firstName: string;
  lastName: string;
  ageAtEventStart: number;
  isMinor: boolean;
  isLeader: boolean;
  data: any;
}

export interface GroupDetail {
  id: string;
  eventId: string;
  name: string;
  joinCode: string;
  leaderRegistrationId: string;
  leaderName: string;
  memberCount: number;
  members: GroupMember[];
}

export async function createGroup(eventId: string, name: string): Promise<GroupDetail> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/groups`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ name }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error: any = new Error(err.detail || 'Založení skupiny se nezdařilo');
    error.status = res.status;
    error.code = err.code;
    throw error;
  }
  return res.json();
}

export async function getGroups(eventId: string): Promise<{ items: GroupDetail[] }> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/groups`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) throw new Error('Nepodařilo se načíst skupiny');
  return res.json();
}

export async function joinGroup(eventId: string, code: string): Promise<any> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/groups/join`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify({ code }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error: any = new Error(err.detail || 'Připojení do skupiny se nezdařilo');
    error.status = res.status;
    error.code = err.code;
    throw error;
  }
  return res.json();
}

export async function getGroupDetail(eventId: string, groupId: string): Promise<GroupDetail> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/groups/${groupId}`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) throw new Error('Nepodařilo se načíst detail skupiny');
  return res.json();
}

export async function removeGroupMember(eventId: string, groupId: string, registrationId: string): Promise<void> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/groups/${groupId}/members/${registrationId}`, {
    method: 'DELETE',
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    const error: any = new Error(err.detail || 'Odebrání člena se nezdařilo');
    error.status = res.status;
    error.code = err.code;
    throw error;
  }
}
