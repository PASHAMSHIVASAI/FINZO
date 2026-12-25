import csv
import io
from flask import Blueprint, Response, flash, redirect, render_template, request, url_for

from database.db import get_db
from services.auth_service import (
    change_user_password,
    get_account_stats,
    get_current_user,
    login_required,
    update_user_profile,
    update_user_settings,
)
from services.demo_service import (
    populate_sample_employee_data,
    user_has_financial_records,
    validate_sample_income,
)


account_bp = Blueprint("account", __name__)


@account_bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = get_current_user()
    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        email = request.form.get("email", "")
        phone = request.form.get("phone", "")

        updated, err = update_user_profile(user["id"], full_name, email, phone)
        if err:
            flash(err, "danger")
        else:
            user = updated
            flash("Profile details updated successfully.", "success")
            return redirect(url_for("account.profile"))

    stats = get_account_stats(user["id"])
    return render_template("app/profile.html", active_nav="profile", profile=user, stats=stats)


@account_bp.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    user = get_current_user()
    if request.method == "POST":
        action = request.form.get("action", "preferences")

        if action == "preferences":
            currency = request.form.get("currency", "₹")
            alert_threshold = request.form.get("alert_threshold", 80)
            notify_warn = request.form.get("notify_budget_warning") == "on"
            notify_exc = request.form.get("notify_budget_exceeded") == "on"
            notify_over = request.form.get("notify_overspending") == "on"
            update_user_settings(
                user["id"], currency, alert_threshold, notify_warn, notify_exc, notify_over
            )
            flash("Account & notification preferences saved.", "success")
            return redirect(url_for("account.settings"))

        if action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")
            ok, err = change_user_password(user["id"], current_pw, new_pw, confirm_pw)
            if ok:
                flash("Password changed successfully.", "success")
            else:
                flash(err, "danger")
            return redirect(url_for("account.settings"))

        if action == "load_sample":
            raw_income = request.form.get("monthly_income", "")
            monthly_income, err = validate_sample_income(raw_income)
            if err:
                flash(err, "danger")
                return redirect(url_for("account.settings"))

            has_existing = user_has_financial_records(user["id"])
            confirm_replace = request.form.get("confirm_replace") == "on"
            if has_existing and not confirm_replace:
                flash(
                    "Existing records were detected in your account. Please confirm replacement to prevent duplicate sample data.",
                    "warning",
                )
                return redirect(url_for("account.settings"))

            populate_sample_employee_data(
                user["id"], monthly_income=monthly_income, replace_existing=True
            )
            flash(
                f"Generated 6 months of realistic sample records based on {user['currency']}{monthly_income:,.0f}/month.",
                "success",
            )
            return redirect(url_for("dashboard.index"))

        if action == "clear_data":
            db = get_db()
            db.execute("DELETE FROM income WHERE user_id = ?", (user["id"],))
            db.execute("DELETE FROM expenses WHERE user_id = ?", (user["id"],))
            db.execute("DELETE FROM budgets WHERE user_id = ?", (user["id"],))
            db.execute("DELETE FROM prediction_history WHERE user_id = ?", (user["id"],))
            db.commit()
            flash("All your income, expense, budget, and prediction records have been cleared.", "info")
            return redirect(url_for("account.settings"))

    has_existing_data = user_has_financial_records(user["id"])
    return render_template(
        "app/settings.html",
        active_nav="settings",
        has_existing_data=has_existing_data,
    )


@account_bp.route("/settings/export-csv")
@login_required
def export_csv():
    user = get_current_user()
    db = get_db()
    rows = db.execute(
        """
        SELECT 'Income' AS type, income_date AS date, source AS category_or_source,
               '' AS payment_method, amount, description
        FROM income WHERE user_id = ?
        UNION ALL
        SELECT 'Expense' AS type, e.expense_date AS date, c.name AS category_or_source,
               e.payment_method, e.amount, e.description
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        WHERE e.user_id = ?
        ORDER BY date DESC
        """,
        (user["id"], user["id"]),
    ).fetchall()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Type", "Date", "Category / Source", "Payment Method", "Amount", "Description"])
    for r in rows:
        writer.writerow([r["type"], r["date"], r["category_or_source"], r["payment_method"], r["amount"], r["description"]])

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=finzo_financial_records.csv"},
    )
