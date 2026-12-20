from flask import Blueprint

bp = Blueprint("accounts", __name__, url_prefix="/accounts")

from app.modules.accounts import routes  # noqa: E402,F401
