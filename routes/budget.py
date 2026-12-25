from flask import Blueprint, flash, redirect, render_template, request, url_for

from database.db import get_categories
from services.auth_service import get_current_user, login_required
from services.budget_service import copy_previous_month_budgets, get_budget_status, save_budgets
from services.finance_service import MONTH_NAMES, get_available_years, normalize_month_year


budget_bp = Blueprint("budget", __name__)


@budget_bp.route("/budget")
@login_required
def index():
    user = get_current_user()
    month, year = normalize_month_year(request.args.get("month"), request.args.get("year"))
    budget_data = get_budget_status(user["id"], month, year, user.get("alert_threshold", 80))
    return render_template(
        "app/budget.html",
        active_nav="budget",
        budget=budget_data,
        years=get_available_years(user["id"]),
        months=list(enumerate(MONTH_NAMES, start=1)),
    )


@budget_bp.route("/budget/save", methods=["POST"])
@login_required
def save():
    user = get_current_user()
    month, year = normalize_month_year(request.form.get("month"), request.form.get("year"))
    overall_limit = request.form.get("overall_limit")

    cat_limits = {}
    for cat in get_categories():
        cat_limits[cat["id"]] = request.form.get(f"cat_{cat['id']}")

    ok, err = save_budgets(user["id"], month, year, overall_limit, cat_limits)
    if ok:
        flash(f"Budgets updated for {MONTH_NAMES[month - 1]} {year}.", "success")
    else:
        flash(err or "Failed to save budget limits.", "danger")
    return redirect(url_for("budget.index", month=month, year=year))


@budget_bp.route("/budget/copy-previous", methods=["POST"])
@login_required
def copy_previous():
    user = get_current_user()
    month, year = normalize_month_year(request.form.get("month"), request.form.get("year"))
    if copy_previous_month_budgets(user["id"], month, year):
        flash(f"Copied previous month's budgets into {MONTH_NAMES[month - 1]} {year}.", "success")
    else:
        flash("No budget limits found in the previous month to copy.", "warning")
    return redirect(url_for("budget.index", month=month, year=year))
