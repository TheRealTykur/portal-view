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
def app():
    application = create_app(TestConfig)
    yield application
    pool = application.extensions.get("db_pool")
    if pool:
        pool.close()


@pytest.fixture()
def client(app):
    return app.test_client()
