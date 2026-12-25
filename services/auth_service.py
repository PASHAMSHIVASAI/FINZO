import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
PHONE_REGEX = re.compile(r"^\+?[0-9]{7,15}$")


def parse_identifier(raw_identifier: str):
    """Classify an identifier string as ('email', value) or ('phone', value), or (None, error)."""
    cleaned = (raw_identifier or "").strip()
    if not cleaned:
        return None, None, "Email address or phone number is required."

    if "@" in cleaned:
        normalized = cleaned.lower()
        if not EMAIL_REGEX.match(normalized):
            return None, None, "Please enter a valid email address."
        return "email", normalized, None

    compact = re.sub(r"[\s\-()]", "", cleaned)
    if not PHONE_REGEX.match(compact):
        return None, None, "Please enter a valid email address or 7-15 digit phone number."
    return "phone", compact, None


def validate_email(email: str):
    cleaned = (email or "").strip().lower()
    if not cleaned:
        return None, None
    if not EMAIL_REGEX.match(cleaned):
        return None, "Please enter a valid email address."
    return cleaned, None


def validate_phone(phone: str):
    cleaned = re.sub(r"[\s\-()]", "", (phone or "").strip())
    if not cleaned:
        return None, None
    if not PHONE_REGEX.match(cleaned):
        return None, "Please enter a valid phone number (7-15 digits)."
    return cleaned, None


def get_user_by_id(user_id: int):
    """Fetch user row dictionary excluding password hash."""
    if not user_id:
        return None
    db = get_db()
    row = db.execute(
        """
        SELECT id, full_name, email, phone, currency, alert_threshold,
               notify_budget_warning, notify_budget_exceeded, notify_overspending,
               created_at, updated_at
        FROM users
        WHERE id = ?
        """,
        (user_id,),
    ).fetchone()
    return dict(row) if row else None


def get_current_user():
    """Return currently authenticated user from Flask session."""
    user_id = session.get("user_id")
    if not user_id:
        return None
    return get_user_by_id(user_id)


def login_required(view_func):
    """Require an authenticated user in session for HTML or JSON routes."""

    @wraps(view_func)
    def wrapped(*args, **kwargs):
        user = get_current_user()
        if not user:
            session.pop("user_id", None)
            if request.path.startswith("/api/") or request.is_json:
                return jsonify({"error": "Authentication required."}), 401
            return redirect(url_for("public.login", next=request.full_path.rstrip("?")))
        return view_func(*args, **kwargs)

    return wrapped


def register_user(full_name: str, identifier: str, password: str, confirm_password: str):
    """Validate and register a new FINZO user account."""
    name = (full_name or "").strip()
    if len(name) < 2:
        return None, "Full name must be at least 2 characters."

    id_type, normalized_id, id_err = parse_identifier(identifier)
    if id_err:
        return None, id_err

    if not password or len(password) < 6:
        return None, "Password must be at least 6 characters long."
    if password != confirm_password:
        return None, "Password and confirm password do not match."

    db = get_db()
    if id_type == "email":
        existing = db.execute("SELECT id FROM users WHERE email = ?", (normalized_id,)).fetchone()
        if existing:
            return None, "An account with this email address already exists."
        email, phone = normalized_id, None
    else:
        existing = db.execute("SELECT id FROM users WHERE phone = ?", (normalized_id,)).fetchone()
        if existing:
            return None, "An account with this phone number already exists."
        email, phone = None, normalized_id

    password_hash = generate_password_hash(password)
    cur = db.execute(
        """
        INSERT INTO users (full_name, email, phone, password_hash)
        VALUES (?, ?, ?, ?)
        """,
        (name, email, phone, password_hash),
    )
    db.commit()
    return get_user_by_id(cur.lastrowid), None


def authenticate_user(identifier: str, password: str):
    """Authenticate a user by email or phone number and password."""
    id_type, normalized_id, id_err = parse_identifier(identifier)
    if id_err:
        return None, "Please enter a valid email address or phone number."
    if not password:
        return None, "Password is required."

    db = get_db()
    if id_type == "email":
        row = db.execute("SELECT * FROM users WHERE email = ?", (normalized_id,)).fetchone()
    else:
        row = db.execute("SELECT * FROM users WHERE phone = ?", (normalized_id,)).fetchone()

    if not row or not check_password_hash(row["password_hash"], password):
        return None, "Invalid credentials. Please check your email/phone and password."

    return get_user_by_id(row["id"]), None


def update_user_profile(user_id: int, full_name: str, email: str, phone: str):
    """Update user profile information while enforcing uniqueness."""
    name = (full_name or "").strip()
    if len(name) < 2:
        return None, "Full name must be at least 2 characters."

    clean_email, email_err = validate_email(email)
    if email_err:
        return None, email_err

    clean_phone, phone_err = validate_phone(phone)
    if phone_err:
        return None, phone_err

    if not clean_email and not clean_phone:
        return None, "At least one contact method (email or phone number) is required."

    db = get_db()
    if clean_email:
        dup = db.execute(
            "SELECT id FROM users WHERE email = ? AND id != ?", (clean_email, user_id)
        ).fetchone()
        if dup:
            return None, "Another account already uses this email address."

    if clean_phone:
        dup = db.execute(
            "SELECT id FROM users WHERE phone = ? AND id != ?", (clean_phone, user_id)
        ).fetchone()
        if dup:
            return None, "Another account already uses this phone number."

    db.execute(
        """
        UPDATE users
        SET full_name = ?, email = ?, phone = ?, updated_at = datetime('now')
        WHERE id = ?
        """,
        (name, clean_email, clean_phone, user_id),
    )
    db.commit()
    return get_user_by_id(user_id), None


def change_user_password(user_id: int, current_password: str, new_password: str, confirm_password: str):
    """Verify current password and update to a new hashed password."""
    db = get_db()
    row = db.execute("SELECT password_hash FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row or not check_password_hash(row["password_hash"], current_password or ""):
        return False, "Current password is incorrect."
    if not new_password or len(new_password) < 6:
        return False, "New password must be at least 6 characters long."
    if new_password != confirm_password:
        return False, "New password and confirmation do not match."

    new_hash = generate_password_hash(new_password)
    db.execute(
        "UPDATE users SET password_hash = ?, updated_at = datetime('now') WHERE id = ?",
        (new_hash, user_id),
    )
    db.commit()
    return True, None


def update_user_settings(
    user_id: int,
    currency: str,
    alert_threshold: int,
    notify_budget_warning: bool,
    notify_budget_exceeded: bool,
    notify_overspending: bool,
):
    """Update user preferences for currency display, alert threshold, and notifications."""
    allowed_currencies = {"₹", "$", "€", "£"}
    curr = currency if currency in allowed_currencies else "₹"
    try:
        threshold = int(alert_threshold)
    except (TypeError, ValueError):
        threshold = 80
    threshold = max(50, min(99, threshold))

    db = get_db()
    db.execute(
        """
        UPDATE users
        SET currency = ?,
            alert_threshold = ?,
            notify_budget_warning = ?,
            notify_budget_exceeded = ?,
            notify_overspending = ?,
            updated_at = datetime('now')
        WHERE id = ?
        """,
        (
            curr,
            threshold,
            1 if notify_budget_warning else 0,
            1 if notify_budget_exceeded else 0,
            1 if notify_overspending else 0,
            user_id,
        ),
    )
    db.commit()
    return get_user_by_id(user_id)


def create_password_reset_token(identifier: str, full_name: str):
    """Verify identifier + full name match and issue a one-time reset token."""
    id_type, normalized_id, id_err = parse_identifier(identifier)
    if id_err:
        return None, id_err
    name = (full_name or "").strip().lower()
    if not name:
        return None, "Please provide the full name registered on your account."

    db = get_db()
    if id_type == "email":
        row = db.execute("SELECT id, full_name FROM users WHERE email = ?", (normalized_id,)).fetchone()
    else:
        row = db.execute("SELECT id, full_name FROM users WHERE phone = ?", (normalized_id,)).fetchone()

    if not row or row["full_name"].strip().lower() != name:
        return None, "No matching account found for those details."

    token = secrets.token_urlsafe(24)
    expires_at = (datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat()
    db.execute(
        "INSERT INTO password_resets (user_id, token, expires_at) VALUES (?, ?, ?)",
        (row["id"], token, expires_at),
    )
    db.commit()
    return token, None


def verify_reset_token(token: str):
    """Return reset row if token exists, is unused, and has not expired."""
    db = get_db()
    row = db.execute(
        "SELECT * FROM password_resets WHERE token = ? AND used = 0",
        (token,),
    ).fetchone()
    if not row:
        return None
    exp = datetime.fromisoformat(row["expires_at"])
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        return None
    return dict(row)


def reset_password_with_token(token: str, new_password: str, confirm_password: str):
    """Complete a password reset using a valid token."""
    reset_row = verify_reset_token(token)
    if not reset_row:
        return False, "Reset link is invalid or has expired."
    if not new_password or len(new_password) < 6:
        return False, "Password must be at least 6 characters long."
    if new_password != confirm_password:
        return False, "Passwords do not match."

    db = get_db()
    db.execute(
        "UPDATE users SET password_hash = ?, updated_at = datetime('now') WHERE id = ?",
        (generate_password_hash(new_password), reset_row["user_id"]),
    )
    db.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (reset_row["id"],))
    db.commit()
    return True, None


def get_account_stats(user_id: int):
    """Return basic record counts for the user's My Profile summary."""
    db = get_db()
    income_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM income WHERE user_id = ?", (user_id,)
    ).fetchone()["cnt"]
    expense_count = db.execute(
        "SELECT COUNT(*) AS cnt FROM expenses WHERE user_id = ?", (user_id,)
    ).fetchone()["cnt"]
    months_count = db.execute(
        """
        SELECT COUNT(*) AS cnt FROM (
            SELECT substr(income_date, 1, 7) AS ym FROM income WHERE user_id = ?
            UNION
            SELECT substr(expense_date, 1, 7) AS ym FROM expenses WHERE user_id = ?
        )
        """,
        (user_id, user_id),
    ).fetchone()["cnt"]
    return {
        "income_count": income_count,
        "expense_count": expense_count,
        "active_months": months_count,
    }
