# Matice trasovatelnosti (RTM)

| Uživatelský příběh / Požadavek | Popis | Backend moduly / Endpointy | Frontend komponenty | Testy |
|---|---|---|---|---|
| **US-F1.1** | Simulace skautIS přihlášení | `POST /auth/skautis-mock/login`, `GET /auth/skautis-mock/persons` | `LoginModal.tsx`, `AuthContext.tsx` | `test_auth.py` |
| **US-F1.2** | Správa session a odhlášení | `POST /auth/logout`, `GET /auth/me` | `Navbar.tsx`, `AuthContext.tsx` | `test_auth.py` |
| **US-F2.3** | Úprava akce pořadatelem / adminem | `PATCH /events/{eventId}` | `EventList.tsx` | `test_events.py` |
| **US-F8.1** | Založení akce administrátorem | `POST /events` | `EventList.tsx` | `test_events.py` |
| **NFR-7** | Uživatelské rozhraní v češtině | Celý backend i frontend | Všechny komponenty (cs) | Vitest & Pytest |
