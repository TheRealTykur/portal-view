from flask import Blueprint

bp = Blueprint("budget", __name__, url_prefix="/budget")

from app.modules.budget import routes  # noqa: E402,F401
