
from flask import Flask, render_template

from app.config import Config
from app.core.database import init_db_pool
from app.core.navigation import NAVIGATION

from app.modules.accounts import bp as accounts_bp
from app.modules.transactions import bp as transactions_bp
from app.modules.reports import bp as reports_bp
from app.modules.debts import bp as debts_bp
from app.modules.debt_payments import bp as debt_payments_bp
from app.modules.utilities import bp as utilities_bp
from app.modules.budget import bp as budget_bp


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # Initialize a separate database pool for this worker.
    init_db_pool(app)

    app.register_blueprint(accounts_bp)
    app.register_blueprint(transactions_bp)
    app.register_blueprint(reports_bp)
    app.register_blueprint(debts_bp)
    app.register_blueprint(debt_payments_bp)
    app.register_blueprint(utilities_bp)
    app.register_blueprint(budget_bp)

    @app.get("/")
    def home():
        from datetime import datetime
        from zoneinfo import ZoneInfo
        from app.core.database import get_pool
        from app.modules.reports.dashboard import build_dashboard

        with get_pool().connection() as connection:
            dashboard = build_dashboard(
                connection, datetime.now(ZoneInfo("America/New_York")).date()
            )
        return render_template("home.html", navigation=NAVIGATION, **dashboard)

    @app.get("/health")
    def health():
        from app.core.database import check_database

        result = check_database()
        status_code = (
            200 if result["database"] == "connected" else 503
        )

        return result, status_code

    return app
