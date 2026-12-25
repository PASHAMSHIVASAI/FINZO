from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from services.auth_service import (
    authenticate_user,
    create_password_reset_token,
    get_current_user,
    register_user,
    reset_password_with_token,
    verify_reset_token,
)
from services.demo_service import ensure_demo_user


public_bp = Blueprint("public", __name__)


@public_bp.route("/")
def landing():
    user = get_current_user()
    return render_template("landing.html", current_user=user)


@public_bp.route("/register", methods=["GET", "POST"])
def register():
    if get_current_user():
        return redirect(url_for("dashboard.index"))

    form_data = {"full_name": "", "identifier": ""}
    if request.method == "POST":
        full_name = request.form.get("full_name", "")
        identifier = request.form.get("identifier", "")
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        form_data = {"full_name": full_name, "identifier": identifier}

        user, err = register_user(full_name, identifier, password, confirm_password)
        if err:
            flash(err, "danger")
            return render_template("auth/register.html", form_data=form_data), 400

        session.clear()
        session["user_id"] = user["id"]
        session.permanent = True
        flash(f"Welcome to FINZO, {user['full_name']}! Your account is ready.", "success")
        return redirect(url_for("dashboard.index"))

    return render_template("auth/register.html", form_data=form_data)


@public_bp.route("/login", methods=["GET", "POST"])
def login():
    if get_current_user():
        return redirect(url_for("dashboard.index"))

    identifier = ""
    if request.method == "POST":
        identifier = request.form.get("identifier", "")
        password = request.form.get("password", "")

        user, err = authenticate_user(identifier, password)
        if err:
            flash(err, "danger")
            return render_template("auth/login.html", identifier=identifier), 401

        session.clear()
        session["user_id"] = user["id"]
        session.permanent = True
        next_url = request.args.get("next")
        if next_url and next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        return redirect(url_for("dashboard.index"))

    return render_template("auth/login.html", identifier=identifier)


@public_bp.route("/demo-login", methods=["POST"])
def demo_login():
    """Sign into the seeded employee demo account (₹30,000/month sample dataset)."""
    demo_user_id = ensure_demo_user()
    session.clear()
    session["user_id"] = demo_user_id
    session.permanent = True
    flash("Signed into the FINZO Demo Employee account (₹30,000/month sample data).", "info")
    return redirect(url_for("dashboard.index"))


@public_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    reset_url = None
    if request.method == "POST":
        identifier = request.form.get("identifier", "")
        full_name = request.form.get("full_name", "")
        token, err = create_password_reset_token(identifier, full_name)
        if err:
            flash(err, "danger")
        else:
            reset_url = url_for("public.reset_password", token=token, _external=False)
            flash("Account verified. Use the secure reset link below within 30 minutes.", "success")
    return render_template("auth/forgot_password.html", reset_url=reset_url)


@public_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    token_row = verify_reset_token(token)
    if not token_row:
        flash("Password reset link is invalid or has expired.", "danger")
        return redirect(url_for("public.forgot_password"))

    if request.method == "POST":
        new_pw = request.form.get("new_password", "")
        confirm_pw = request.form.get("confirm_password", "")
        ok, err = reset_password_with_token(token, new_pw, confirm_pw)
        if not ok:
            flash(err, "danger")
            return render_template("auth/reset_password.html", token=token), 400
        flash("Your password has been reset. Please log in.", "success")
        return redirect(url_for("public.login"))

    return render_template("auth/reset_password.html", token=token)


@public_bp.route("/logout", methods=["GET", "POST"])
def logout():
    session.clear()
    flash("You have been logged out securely.", "info")
    return redirect(url_for("public.login"))
