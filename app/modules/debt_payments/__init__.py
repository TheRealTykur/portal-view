from flask import Blueprint

bp = Blueprint("debt_payments", __name__, url_prefix="/debt-payments")

from app.modules.debt_payments import routes  # noqa: E402,F401
