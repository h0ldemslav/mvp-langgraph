# Návod na spuštění a vývoj (README)

## 1. Lokální spuštění pomocí Docker Compose (doporučeno)

Projekt lze spustit jedním příkazem v kořeni repozitáře (NFR-8):

```bash
docker compose up --build
```

Tento příkaz automaticky spustí:
- **Databázi PostgreSQL** na portu `5432`
- **Backend FastAPI** na adrese `http://localhost:8080/api/v1` (včetně automatického seedování výchozí akce)
- **Frontend Vite + React** na adrese `http://localhost:3000`

## 2. Testovací prostředí a endpointy

Při spuštění v testovacím režimu (`APP_ENV=test`) jsou dostupné testovací endpointy:
- `POST /api/v1/test/reset` – resetuje databázi a nahraje výchozí data (včetně akce s UUID `11111111-1111-4111-8111-111111111111`).
- `POST /api/v1/test/login-as` – přihlášení pod zadaným e-mailem.
- `POST /api/v1/test/bulk-users` – vytvoření hromadných uživatelů.

## 3. Spuštění testů

### Backend (Pytest):
```bash
cd backend
pytest --cov=app
```

### Frontend (Vitest):
```bash
cd frontend
npm test
```
