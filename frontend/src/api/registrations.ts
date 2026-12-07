const API_URL = (import.meta as any).env?.VITE_API_URL || 'http://localhost:8080/api/v1';

export interface RegistrationInput {
  role: string;
  groupCode?: string | null;
  data: {
    basic: {
      firstName: string;
      lastName: string;
      birthDate: string;
    };
    contact: {
      email: string;
      phone?: string | null;
    };
    health?: {
      conditions?: string | null;
      allergies?: string | null;
      medications?: string | null;
    };
    diet?: {
      notes?: string | null;
    };
  };
}

export interface RegistrationPatchInput {
  data: {
    basic?: {
      firstName?: string;
      lastName?: string;
      birthDate?: string;
    };
    contact?: {
      email?: string;
      phone?: string | null;
    };
    health?: {
      conditions?: string | null;
      allergies?: string | null;
      medications?: string | null;
    };
    diet?: {
      notes?: string | null;
    };
  };
}

export async function createRegistration(eventId: string, payload: RegistrationInput): Promise<any> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/registrations`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    const error: any = new Error(errData.detail || 'Registrace se nezdařila');
    error.status = res.status;
    error.code = errData.code;
    error.existingRegistrationId = errData.existingRegistrationId;
    error.errors = errData.errors;
    throw error;
  }
  return res.json();
}

export async function getMyRegistration(eventId: string): Promise<any> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/registrations/me`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    const error: any = new Error(errData.detail || 'Nepodařilo se načíst registraci');
    error.status = res.status;
    throw error;
  }
  return res.json();
}

export async function patchMyRegistration(eventId: string, payload: RegistrationPatchInput): Promise<any> {
  const token = localStorage.getItem('junak_token');
  const res = await fetch(`${API_URL}/events/${eventId}/registrations/me`, {
    method: 'PATCH',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const errData = await res.json().catch(() => ({}));
    const error: any = new Error(errData.detail || 'Aktualizace registrace se nezdařila');
    error.status = res.status;
    error.code = errData.code;
    error.errors = errData.errors;
    throw error;
  }
  return res.json();
}
