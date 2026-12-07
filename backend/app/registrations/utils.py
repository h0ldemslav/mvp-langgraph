import random

ALLOWED_CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

def generate_registration_code() -> str:
    """
    Generates an 8-character unique identification code matching ^[A-HJKMNP-Z2-9]{8}$
    excluding easily confusable characters (0/O, 1/I/L).
    """
    while True:
        code = "".join(random.choices(ALLOWED_CODE_CHARS, k=8))
        if not any(c in code for c in ["0", "O", "1", "I", "L"]):
            return code
