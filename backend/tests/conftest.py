"""Suite-wide fixtures.

The autouse clean_db fixture resets the test database before EVERY test in
every module, so any test file can be run standalone (previously the reset
lived only in test_api.py, which left stale rows when other modules ran
alone)."""
import pytest


@pytest.fixture(autouse=True)
def clean_db():
    from tests.test_api import engine, Base
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
