
import atexit

from flask import current_app
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool


def init_db_pool(app):
    """Create and initialize a PostgreSQL connection pool for this worker."""

    required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not app.config.get(key)]

    if missing:
        raise RuntimeError(
            "Missing database configuration: " + ", ".join(missing)
        )

    # Avoid initializing the same application's pool twice.
    if "db_pool" in app.extensions:
        return

    conninfo = make_conninfo(
        host=app.config["DB_HOST"],
        port=app.config["DB_PORT"],
        dbname=app.config["DB_NAME"],
        user=app.config["DB_USER"],
        password=app.config["DB_PASSWORD"],
        connect_timeout=5,
    )

    pool = ConnectionPool(
        conninfo=conninfo,
        min_size=app.config["DB_MIN_POOL_SIZE"],
        max_size=app.config["DB_MAX_POOL_SIZE"],
        open=False,
    )

    try:
        # Open the pool and wait for initial connections.
        pool.open(wait=True, timeout=10)

    except Exception:
        pool.close()
        raise

    app.extensions["db_pool"] = pool

    # Close this worker's pool when its Python process exits.
    atexit.register(close_db_pool, app)


def close_db_pool(app):
    """Gracefully close the application's PostgreSQL connection pool."""

    pool = app.extensions.pop("db_pool", None)

    if pool is not None:
        pool.close()


def get_pool():
    return current_app.extensions["db_pool"]


def check_database():
    try:
        with get_pool().connection() as connection:
            row = connection.execute("SELECT 1;").fetchone()

        return {
            "application": "healthy",
            "database": "connected",
            "test_query": row[0],
        }

    except Exception:
        current_app.logger.exception("Database health check failed")

        return {
            "application": "running",
            "database": "unavailable",
            "message": (
                "Check the database host, port, credentials, "
                "and connection pool."
            ),
        }
