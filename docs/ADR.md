# Architektonická a bezpečnostní rozhodnutí (ADR)

## 1. Autentizace a simulace skautIS
- **Rozhodnutí:** Využít jednotný koncový bod simulace skautISu (`/auth/skautis-mock/*`) vracející fiktivní osoby se seedovanými daty.
- **Odůvodnění:** Umožňuje plné testování a reálné chování přihlášení bez závislosti na produkčním skautIS API.

## 2. JWT a správa session
- **Rozhodnutí:** Stateless JWT podepsané symetrickým klíčem s in-memory revokačním setem pro odhlášení (`POST /auth/logout`).
- **Odůvodnění:** Splňuje bezpečnostní požadavky na okamžité zneplatnění tokenu při odhlášení.

## 3. RBAC a bezpečnostní kontroly
- **Rozhodnutí:** Všechny kontroly oprávnění (např. admin akce, editace událostí) probíhají striktně na serveru v FastAPI závislostech (`get_current_user`, ověření `is_admin`).
- **Odůvodnění:** Ochrana před obcházením bezpečnostních pravidel na klientské straně.
