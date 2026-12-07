# Architektura systému – Registrační systém akcí pro Junák

## 1. Přehled architektury
Tento systém je postaven jako moderní webová aplikace rozdělená na:
- **Backend (`/backend`):** FastAPI (Python 3.11+) poskytující RESTful JSON API dle specifikace v `openAPI.yaml`.
- **Databáze (`PostgreSQL`):** Úložiště pro uživatele, akce, programy a registrace. Využívá SQLAlchemy ORM a Alembic migrace.
- **Frontend (`/frontend`):** React 18+ s TypeScriptem a TailwindCSS, komunikující s backendem přes REST API.

## 2. Autentizace a bezpečnost
- **SkautIS Simulace:** Přihlášení probíhá výhradně přes simulované skautIS osoby (bez hesel). Při prvním přihlášení se uživatelský profil automaticky vytvoří v DB.
- **JWT tokeny:** Vydávané přístupové tokeny jsou ověřovány pomocí Bearer autentizace (`get_current_user`). Odhlášení přidává token do revokačního setu.
- **RBAC (Role-Based Access Control):** Striktně vynucovaná práva administrátorů (např. vytváření a úprava akcí) na serverové straně.

## 3. Transakční zamykání a konzistence
Databáze PostgreSQL 16+ zajišťuje plnou transakční integritu při souběžných operacích, např. při přihlašování na akce či programy s omezenou kapacitou.
