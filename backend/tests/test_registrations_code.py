import pytest
from app.registrations import generate_registration_code
import re

def test_generate_registration_code():
    code_pattern = re.compile(r"^[A-HJKMNP-Z2-9]{8}$")
    codes = set()
    for _ in range(100):
        code = generate_registration_code()
        assert code_pattern.match(code)
        assert "0" not in code
        assert "O" not in code
        assert "1" not in code
        assert "I" not in code
        assert "L" not in code
        codes.add(code)
    # Check random uniqueness (unlikely to collide in 100)
    assert len(codes) == 100
