import random

# Strict allowed characters excluding 0, O, 1, I, L and including all uppercase letters A-Z (except O, I) and digits 2-9
ALLOWED_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

def generate_registration_code() -> str:
    """Generates a random 8-character registration code strictly matching ^[A-HJKMNP-Z2-9]{8}$ excluding 0, O, 1, I, L."""
    while True:
        code = "".join(random.choices(ALLOWED_CHARS, k=8))
        if not any(c in code for c in ["0", "O", "1", "I", "L"]):
            return code
