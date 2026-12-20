from flask import render_template
from app.modules.accounts import bp


@bp.get("/")
def index():
    return render_template(
        "module_placeholder.html",
        title="Accounts",
        description="Account management will be added in the next development stage.",
    )
