import os

import pytest


@pytest.fixture(autouse=True)
def isolate_rate_limit_state():
    os.environ["ENV"] = "test"
    os.environ["RATE_LIMIT_PER_MIN"] = "10000"
    try:
        from app.main import _rate
    except ImportError:
        _rate = None
    if _rate is not None:
        _rate.clear()
    yield
    if _rate is not None:
        _rate.clear()
