from flask import render_template
from app.modules.transactions import bp


@bp.get("/")
def index():
    return render_template(
        "module_placeholder.html",
        title="Transactions",
        description="Transaction entry and history will be added in the next development stage.",
    )
