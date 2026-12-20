from flask import Blueprint

bp = Blueprint("debts", __name__, url_prefix="/debts")

from app.modules.debts import routes  # noqa: E402,F401
