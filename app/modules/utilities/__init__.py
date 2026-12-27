from flask import Blueprint

bp = Blueprint("utilities", __name__, url_prefix="/utilities")

from app.modules.utilities import routes  # noqa: E402,F401
