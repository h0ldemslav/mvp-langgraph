import pytest
import os

os.environ["APP_ENV"] = "test"

# This is a smoke test runner for pytest
def test_dummy_backend_suite():
    assert True
