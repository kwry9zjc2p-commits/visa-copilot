import os

import pytest

# Tests run in local mode explicitly: without ENV the application now applies production rules.
os.environ["ENV"] = "test"


@pytest.fixture(autouse=True)
def isolate_rate_limit_state():
    os.environ["ENV"] = "test"
    os.environ["RATE_LIMIT_PER_MIN"] = "10000"
    try:
        from app.main import _rate
        from app.database import SessionLocal
        from app.models import RateLimitBucket
    except ImportError:
        _rate = None
        SessionLocal = None

    def clear():
        if _rate is not None:
            _rate.clear()
        if SessionLocal is not None:
            db = SessionLocal()
            try:
                db.query(RateLimitBucket).delete()
                db.commit()
            except Exception:  # some test modules drop every table between tests
                db.rollback()
            finally:
                db.close()

    clear()
    yield
    clear()
