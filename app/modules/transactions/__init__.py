from flask import Blueprint

bp = Blueprint("transactions", __name__, url_prefix="/transactions")

from app.modules.transactions import routes  # noqa: E402,F401
