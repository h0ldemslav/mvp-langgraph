const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface SkautisPerson {
  personId: string;
  firstName: string;
  lastName: string;
  birthDate: string;
  email: string;
  phone?: string | null;
  unit?: string | null;
  isAdmin: boolean;
}

export interface AuthUser {
  id: string;
  personId: string;
  firstName: string;
  lastName: string;
  birthDate?: string | null;
  email: string;
  phone?: string | null;
  unit?: string | null;
  roles: string[];
}

export async function getSkautisMockPersons(): Promise<{ items: SkautisPerson[] }> {
  const res = await fetch(`${API_URL}/auth/skautis-mock/persons`);
  if (!res.ok) throw new Error('Failed to fetch mock persons');
  return res.json();
}

export async function loginSkautisMock(personId: string): Promise<{ token: string; user: AuthUser; prefill: any }> {
  const res = await fetch(`${API_URL}/auth/skautis-mock/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ personId }),
  });
  if (!res.ok) throw new Error('Login failed');
  return res.json();
}

export async function getAuthMe(): Promise<{ user: AuthUser; registrations: any[] }> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${token}` },
  });
  if (!res.ok) throw new Error('Unauthorized');
  return res.json();
}

export async function logoutUser(): Promise<void> {
  const token = localStorage.getItem('junak_token');
  await fetch(`${API_URL}/auth/logout`, {
    method: 'POST',
    headers: { Authorization: `Bearer ${token}` },
  });
}
