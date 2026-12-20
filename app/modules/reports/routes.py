from flask import render_template
from app.modules.reports import bp


@bp.get("/summary")
def summary():
    return render_template(
        "module_placeholder.html",
        title="Account Summary",
        description="Financial summary reports will be added after database connectivity is verified.",
    )


@bp.get("/holdings")
def holdings():
    return render_template(
        "module_placeholder.html",
        title="Holdings",
        description="Holdings reports will be added after database connectivity is verified.",
    )
