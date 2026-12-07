# Matice trasovatelnosti (RTM)

| Uživatelský příběh / Požadavek | Popis | Backend moduly / Endpointy | Frontend komponenty | Testy |
|---|---|---|---|---|
| **US-F1.1** | Simulace skautIS přihlášení | `POST /auth/skautis-mock/login`, `GET /auth/skautis-mock/persons` | `LoginModal.tsx`, `AuthContext.tsx` | `test_auth.py` |
| **US-F1.2** | Správa session a odhlášení | `POST /auth/logout`, `GET /auth/me` | `Navbar.tsx`, `AuthContext.tsx` | `test_auth.py` |
| **US-F2.1** | Registrace na akci jednotlivcem | `POST /events/{eventId}/registrations` | `RegistrationModal.tsx` | `test_registrations.py` |
| **US-F2.2** | Validace kapacit a časových oken | `POST /events/{eventId}/registrations` | `RegistrationModal.tsx` | `test_registrations.py` |
| **US-F2.3** | Úprava akce pořadatelem / adminem | `PATCH /events/{eventId}` | `EventList.tsx` | `test_events.py` |
| **US-F2.4** | Úprava vlastních údajů v registraci | `PATCH /events/{eventId}/registrations/me` | `RegistrationDetailView.tsx` | `test_registrations.py` |
| **US-F2.5** | Ochrana před duplicitními registracemi | `POST /events/{eventId}/registrations` | `RegistrationModal.tsx` | `test_registrations.py` |
| **US-F3.1** | Generování unikátního 8místného kódu | `POST /events/{eventId}/registrations` | `RegistrationModal.tsx` | `test_registrations.py` |
| **US-F3.2** | Zobrazení detailu vlastní registrace | `GET /events/{eventId}/registrations/me` | `RegistrationDetailView.tsx` | `test_registrations.py` |
| **US-F8.1** | Založení akce administrátorem | `POST /events` | `EventList.tsx` | `test_events.py` |
| **NFR-7** | Uživatelské rozhraní v češtině | Celý backend i frontend | Všechny komponenty (cs) | Vitest & Pytest |
