import pytest
from app import create_app


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-key"
    DB_HOST = "localhost"
    DB_PORT = 5432
    DB_NAME = "postgres"
    DB_USER = "test"
    DB_PASSWORD = "test"
    DB_MIN_POOL_SIZE = 1
    DB_MAX_POOL_SIZE = 2


@pytest.fixture()
def app(monkeypatch):
    # Route tests use fake database connections and do not require a live DB.
    monkeypatch.setattr("app.init_db_pool", lambda application: None)
    return create_app(TestConfig)


@pytest.fixture()
def client(app):
    return app.test_client()
