from flask import current_app
from psycopg_pool import ConnectionPool


def init_db_pool(app):
    required = ("DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD")
    missing = [key for key in required if not app.config.get(key)]
    if missing:
        raise RuntimeError(
            "Missing database configuration: " + ", ".join(missing)
        )

    conninfo = (
        f"host={app.config['DB_HOST']} "
        f"port={app.config['DB_PORT']} "
        f"dbname={app.config['DB_NAME']} "
        f"user={app.config['DB_USER']} "
        f"password={app.config['DB_PASSWORD']} "
        "connect_timeout=5"
    )

    app.extensions["db_pool"] = ConnectionPool(
        conninfo=conninfo,
        min_size=app.config["DB_MIN_POOL_SIZE"],
        max_size=app.config["DB_MAX_POOL_SIZE"],
        open=False,
    )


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
            "message": "Check the database host, port, credentials, and network access.",
        }
