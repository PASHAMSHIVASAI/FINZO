from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for

from services.auth_service import get_current_user, login_required
from services.finance_service import (
    INCOME_SOURCES,
    MONTH_NAMES,
    add_income,
    delete_income,
    get_available_years,
    list_income,
    update_income,
)


income_bp = Blueprint("income", __name__)


@income_bp.route("/income")
@login_required
def index():
    user = get_current_user()
    month_raw = request.args.get("month", "").strip()
    year_raw = request.args.get("year", "").strip()
    source = request.args.get("source", "").strip()
    search = request.args.get("search", "").strip()

    month = int(month_raw) if month_raw.isdigit() and 1 <= int(month_raw) <= 12 else None
    year = int(year_raw) if year_raw.isdigit() else None

    records = list_income(user["id"], month=month, year=year, source=source or None, search=search or None)
    total_filtered = round(sum(r["amount"] for r in records), 2)

    today = date.today()
    current_month_records = list_income(user["id"], month=today.month, year=today.year)
    current_month_total = round(sum(r["amount"] for r in current_month_records), 2)

    return render_template(
        "app/income.html",
        active_nav="income",
        records=records,
        total_filtered=total_filtered,
        current_month_total=current_month_total,
        sources=INCOME_SOURCES,
        years=get_available_years(user["id"]),
        months=list(enumerate(MONTH_NAMES, start=1)),
        filters={
            "month": month_raw,
            "year": year_raw,
            "source": source,
            "search": search,
        },
        today_iso=today.isoformat(),
    )


@income_bp.route("/income/add", methods=["POST"])
@login_required
def create():
    user = get_current_user()
    amount = request.form.get("amount")
    source = request.form.get("source", "")
    income_date = request.form.get("income_date", "")
    description = request.form.get("description", "")

    record, err = add_income(user["id"], amount, source, income_date, description)
    if err:
        flash(err, "danger")
    else:
        flash(f"Added income entry ({record['source']}: {user['currency']}{record['amount']:,.2f}).", "success")
    return redirect(url_for("income.index"))


@income_bp.route("/income/<int:income_id>/edit", methods=["POST"])
@login_required
def edit(income_id):
    user = get_current_user()
    amount = request.form.get("amount")
    source = request.form.get("source", "")
    income_date = request.form.get("income_date", "")
    description = request.form.get("description", "")

    record, err = update_income(user["id"], income_id, amount, source, income_date, description)
    if err:
        flash(err, "danger")
    else:
        flash("Income record updated successfully.", "success")
    return redirect(url_for("income.index"))


@income_bp.route("/income/<int:income_id>/delete", methods=["POST"])
@login_required
def remove(income_id):
    user = get_current_user()
    if delete_income(user["id"], income_id):
        flash("Income record deleted.", "info")
    else:
        flash("Income record not found or unauthorized.", "danger")
    return redirect(url_for("income.index"))
