from flask import Blueprint, jsonify, render_template, request

from services.auth_service import get_current_user, login_required
from services.finance_service import (
    MONTH_NAMES,
    get_available_years,
    get_monthly_dashboard_data,
    normalize_month_year,
)


dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/dashboard")
@login_required
def index():
    """
    Home Dashboard: strictly displays actual financial information for ONE selected month.
    Never displays future prediction figures.
    """
    user = get_current_user()
    month, year = normalize_month_year(request.args.get("month"), request.args.get("year"))
    data = get_monthly_dashboard_data(user["id"], month, year)
    years = get_available_years(user["id"])
    return render_template(
        "app/dashboard.html",
        active_nav="dashboard",
        dashboard=data,
        years=years,
        months=list(enumerate(MONTH_NAMES, start=1)),
    )


@dashboard_bp.route("/api/dashboard")
@login_required
def api_dashboard():
    """JSON endpoint returning strictly selected-month actual dashboard metrics."""
    user = get_current_user()
    month, year = normalize_month_year(request.args.get("month"), request.args.get("year"))
    data = get_monthly_dashboard_data(user["id"], month, year)
    return jsonify(data)
