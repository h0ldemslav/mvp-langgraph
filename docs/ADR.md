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

## 4. Ochrana nezletilých a správa skupin (Slice 3)
- **Rozhodnutí:** Věk účastníka se vypočítává přesně z data narození vůči datu začátku akce (`startDate`). Nezletilý účastník se může registrovat bez kódu skupiny do stavu `awaiting_group` s blokujícím důvodem `MINOR_REQUIRES_GROUP`.
- **Odůvodnění:** Splňuje skautská bezpečnostní pravidla (US-F5), která vyžadují, aby nezletilí byli v oddíle/skupině s plnoletým vedoucím. Vedoucí skupiny musí být plnoletý (`LEADER_MUST_BE_ADULT`) a kód skupiny se generuje ve formátu `^[A-HJKMNP-Z2-9]{6}$`.
