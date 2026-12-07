import random
import string

ALLOWED_CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

def generate_registration_code() -> str:
    """
    Generates an 8-character unique identification code matching ^[A-HJKMNP-Z2-9]{8}$
    excluding easily confusable characters (0/O, 1/I/L).
    """
    return "".join(random.choices(ALLOWED_CODE_CHARS, k=8))
