from __future__ import annotations

import random

ALLOWED_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

def generate_group_code() -> str:
    """Generates a random 6-character group join code matching ^[A-HJKMNP-Z2-9]{6}$ excluding 0, O, 1, I, L."""
    while True:
        code = "".join(random.choices(ALLOWED_CHARS, k=6))
        if not any(c in code for c in ["0", "O", "1", "I", "L"]):
            return code
