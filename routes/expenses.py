from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for

from database.db import get_categories
from services.auth_service import get_current_user, login_required
from services.finance_service import (
    MONTH_NAMES,
    PAYMENT_METHODS,
    add_expense,
    delete_expense,
    get_available_years,
    list_expenses,
    update_expense,
)


expenses_bp = Blueprint("expenses", __name__)


@expenses_bp.route("/expenses")
@login_required
def index():
    user = get_current_user()
    month_raw = request.args.get("month", "").strip()
    year_raw = request.args.get("year", "").strip()
    exact_date = request.args.get("date", "").strip()
    category_raw = request.args.get("category_id", "").strip()
    payment_method = request.args.get("payment_method", "").strip()
    search = request.args.get("search", "").strip()

    month = int(month_raw) if month_raw.isdigit() and 1 <= int(month_raw) <= 12 else None
    year = int(year_raw) if year_raw.isdigit() else None
    category_id = int(category_raw) if category_raw.isdigit() else None

    records = list_expenses(
        user["id"],
        month=month,
        year=year,
        exact_date=exact_date or None,
        category_id=category_id,
        search=search or None,
        payment_method=payment_method or None,
    )
    total_filtered = round(sum(r["amount"] for r in records), 2)
    avg_tx = round(total_filtered / len(records), 2) if records else 0.0

    today = date.today()
    return render_template(
        "app/expenses.html",
        active_nav="expenses",
        records=records,
        total_filtered=total_filtered,
        avg_tx=avg_tx,
        categories=get_categories(),
        payment_methods=PAYMENT_METHODS,
        years=get_available_years(user["id"]),
        months=list(enumerate(MONTH_NAMES, start=1)),
        filters={
            "month": month_raw,
            "year": year_raw,
            "date": exact_date,
            "category_id": category_raw,
            "payment_method": payment_method,
            "search": search,
        },
        today_iso=today.isoformat(),
    )


@expenses_bp.route("/expenses/add", methods=["POST"])
@login_required
def create():
    user = get_current_user()
    amount = request.form.get("amount")
    category_raw = request.form.get("category_id", "")
    expense_date = request.form.get("expense_date", "")
    description = request.form.get("description", "")
    payment_method = request.form.get("payment_method", "UPI")

    if not category_raw.isdigit():
        flash("Please choose a valid expense category.", "danger")
        return redirect(url_for("expenses.index"))

    record, err = add_expense(
        user["id"], amount, int(category_raw), expense_date, description, payment_method
    )
    if err:
        flash(err, "danger")
    else:
        flash(
            f"Expense recorded ({record['category_name']}: {user['currency']}{record['amount']:,.2f}).",
            "success",
        )
    return redirect(url_for("expenses.index"))


@expenses_bp.route("/expenses/<int:expense_id>/edit", methods=["POST"])
@login_required
def edit(expense_id):
    user = get_current_user()
    amount = request.form.get("amount")
    category_raw = request.form.get("category_id", "")
    expense_date = request.form.get("expense_date", "")
    description = request.form.get("description", "")
    payment_method = request.form.get("payment_method", "UPI")

    if not category_raw.isdigit():
        flash("Please choose a valid expense category.", "danger")
        return redirect(url_for("expenses.index"))

    record, err = update_expense(
        user["id"], expense_id, amount, int(category_raw), expense_date, description, payment_method
    )
    if err:
        flash(err, "danger")
    else:
        flash("Expense updated successfully.", "success")
    return redirect(url_for("expenses.index"))


@expenses_bp.route("/expenses/<int:expense_id>/delete", methods=["POST"])
@login_required
def remove(expense_id):
    user = get_current_user()
    if delete_expense(user["id"], expense_id):
        flash("Expense deleted.", "info")
    else:
        flash("Expense record not found or unauthorized.", "danger")
    return redirect(url_for("expenses.index"))
