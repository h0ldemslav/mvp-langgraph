from __future__ import annotations

import random

# Excluded: 0, O, 1, I, L -> allowed: A-H, J-K, M-N, P-Z, 2-9
ALLOWED_CHARS = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"

def generate_registration_code() -> str:
    """Generates a random 8-character registration code excluding 0, O, 1, I, L."""
    return "".join(random.choices(ALLOWED_CHARS, k=8))
