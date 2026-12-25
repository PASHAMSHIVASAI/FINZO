import os
import sqlite3
import tempfile
import pytest

from app import create_app
from config import Config
from database.db import get_categories
from services.prediction_service import generate_future_prediction


@pytest.fixture()
def app():
    fd, db_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)

    class TempTestConfig(Config):
        TESTING = True
        DATABASE_PATH = db_path
        SECRET_KEY = "test-secret-key"

    flask_app = create_app(TempTestConfig)
    yield flask_app

    if os.path.exists(db_path):
        os.remove(db_path)


@pytest.fixture()
def client(app):
    return app.test_client()


def register_and_login(client, full_name, identifier, password="Password123"):
    resp = client.post(
        "/register",
        data={
            "full_name": full_name,
            "identifier": identifier,
            "password": password,
            "confirm_password": password,
        },
        follow_redirects=True,
    )
    assert resp.status_code == 200
    return resp


def test_landing_and_auth_flows(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"FINZO" in res.data
    assert b"Create Free Account" in res.data
    assert b"Login to FINZO" in res.data

    # Protected route redirects when unauthenticated
    unauth = client.get("/dashboard", follow_redirects=False)
    assert unauth.status_code == 302
    assert "/login" in unauth.headers["Location"]

    # Register with email
    reg = register_and_login(client, "Priya Nair", "priya@example.com")
    assert b"Home Dashboard" in reg.data

    # Logout and re-login
    client.get("/logout", follow_redirects=True)
    bad_login = client.post(
        "/login", data={"identifier": "priya@example.com", "password": "wrong"}
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/login",
        data={"identifier": "priya@example.com", "password": "Password123"},
        follow_redirects=True,
    )
    assert good_login.status_code == 200
    assert b"Priya Nair" in good_login.data

    # Register a second user via phone number
    client.get("/logout", follow_redirects=True)
    phone_reg = register_and_login(client, "Rohan Verma", "+919876543211")
    assert b"Rohan Verma" in phone_reg.data


def test_forgot_and_reset_password(client):
    register_and_login(client, "Meera Joshi", "meera@example.com", "OldPass123")
    client.get("/logout", follow_redirects=True)

    res = client.post(
        "/forgot-password",
        data={"identifier": "meera@example.com", "full_name": "Meera Joshi"},
        follow_redirects=True,
    )
    assert res.status_code == 200
    assert b"/reset-password/" in res.data

    # Extract token link
    html = res.data.decode("utf-8")
    token = html.split("/reset-password/")[1].split('"')[0]

    reset_res = client.post(
        f"/reset-password/{token}",
        data={"new_password": "NewPass456", "confirm_password": "NewPass456"},
        follow_redirects=True,
    )
    assert reset_res.status_code == 200

    login_res = client.post(
        "/login",
        data={"identifier": "meera@example.com", "password": "NewPass456"},
        follow_redirects=True,
    )
    assert login_res.status_code == 200
    assert b"Home Dashboard" in login_res.data


def test_selected_month_dashboard_isolation_and_no_predictions(app, client):
    register_and_login(client, "Employee A", "emp_a@example.com")
    with app.app_context():
        cats = {c["name"]: c["id"] for c in get_categories()}

    # Month 1: Oct 2026 -> 30,000 income, 12,000 expense
    client.post(
        "/income/add",
        data={"amount": "30000", "source": "Salary", "income_date": "2026-10-01", "description": "Oct Salary"},
    )
    client.post(
        "/expenses/add",
        data={
            "amount": "8000",
            "category_id": str(cats["Rent"]),
            "expense_date": "2026-10-05",
            "payment_method": "Net Banking",
            "description": "Oct Rent",
        },
    )
    client.post(
        "/expenses/add",
        data={
            "amount": "4000",
            "category_id": str(cats["Food"]),
            "expense_date": "2026-10-12",
            "payment_method": "UPI",
            "description": "Oct Groceries",
        },
    )

    # Month 2: Nov 2026 -> 32,000 income, 16,000 expense
    client.post(
        "/income/add",
        data={"amount": "32000", "source": "Salary", "income_date": "2026-11-01", "description": "Nov Salary"},
    )
    client.post(
        "/expenses/add",
        data={
            "amount": "16000",
            "category_id": str(cats["Shopping"]),
            "expense_date": "2026-11-10",
            "payment_method": "Credit Card",
            "description": "Nov Laptop",
        },
    )

    oct_json = client.get("/api/dashboard?month=10&year=2026").get_json()
    assert oct_json["total_income"] == 30000.0
    assert oct_json["total_expenses"] == 12000.0
    assert oct_json["remaining_balance"] == 18000.0
    assert oct_json["total_savings"] == 18000.0
    assert oct_json["savings_percentage"] == 60.0
    assert "predicted_total" not in oct_json

    nov_json = client.get("/api/dashboard?month=11&year=2026").get_json()
    assert nov_json["total_income"] == 32000.0
    assert nov_json["total_expenses"] == 16000.0
    assert nov_json["remaining_balance"] == 16000.0
    assert nov_json["savings_percentage"] == 50.0

    # Ensure HTML dashboard has no prediction headings or values
    dash_html = client.get("/dashboard?month=10&year=2026").data.decode("utf-8")
    assert "Predicted Total Expenses" not in dash_html
    assert "Oct Groceries" in dash_html
    assert "Nov Laptop" not in dash_html


def test_user_data_isolation_across_accounts(app, client):
    register_and_login(client, "User One", "user1@example.com")
    with app.app_context():
        cats = {c["name"]: c["id"] for c in get_categories()}

    client.post(
        "/income/add",
        data={"amount": "25000", "source": "Salary", "income_date": "2026-12-01", "description": "U1 Salary"},
    )
    client.post(
        "/expenses/add",
        data={
            "amount": "2500",
            "category_id": str(cats["Food"]),
            "expense_date": "2026-12-05",
            "payment_method": "UPI",
            "description": "U1 Secret Meal",
        },
    )

    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    u1_exp_id = conn.execute("SELECT id FROM expenses LIMIT 1").fetchone()[0]
    conn.close()

    # Switch to User Two
    client.get("/logout", follow_redirects=True)
    register_and_login(client, "User Two", "user2@example.com")

    u2_dash = client.get("/api/dashboard?month=12&year=2026").get_json()
    assert u2_dash["total_income"] == 0.0
    assert u2_dash["total_expenses"] == 0.0

    # User Two cannot delete or edit User One's expense
    del_res = client.post(f"/expenses/{u1_exp_id}/delete", follow_redirects=True)
    assert b"unauthorized" in del_res.data.lower() or b"not found" in del_res.data.lower()

    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    still_exists = conn.execute("SELECT COUNT(*) FROM expenses WHERE id = ?", (u1_exp_id,)).fetchone()[0]
    conn.close()
    assert still_exists == 1


def test_expense_filters_budget_alerts_and_analysis(app, client):
    register_and_login(client, "Filter User", "filter@example.com")
    with app.app_context():
        cats = {c["name"]: c["id"] for c in get_categories()}

    client.post("/income/add", data={"amount": "30000", "source": "Salary", "income_date": "2026-11-01", "description": "Nov"})
    client.post("/income/add", data={"amount": "30000", "source": "Salary", "income_date": "2026-12-01", "description": "Dec"})

    client.post("/expenses/add", data={"amount": "1500", "category_id": str(cats["Food"]), "expense_date": "2026-11-15", "payment_method": "UPI", "description": "Nov Food"})
    client.post("/expenses/add", data={"amount": "4500", "category_id": str(cats["Shopping"]), "expense_date": "2026-12-10", "payment_method": "Credit Card", "description": "Winter Jacket"})
    client.post("/expenses/add", data={"amount": "1200", "category_id": str(cats["Food"]), "expense_date": "2026-12-11", "payment_method": "Cash", "description": "Lunch Cafe"})

    # Filter by search and category
    res_search = client.get("/expenses?search=Jacket").data.decode("utf-8")
    assert "Winter Jacket" in res_search
    assert "Lunch Cafe" not in res_search

    res_date = client.get("/expenses?date=2026-12-11").data.decode("utf-8")
    assert "Lunch Cafe" in res_date
    assert "Winter Jacket" not in res_date

    # Save budgets & check exceeded alert
    client.post(
        "/budget/save",
        data={
            "month": "12",
            "year": "2026",
            "overall_limit": "5000",
            f"cat_{cats['Shopping']}": "4000",
        },
        follow_redirects=True,
    )
    budget_html = client.get("/budget?month=12&year=2026").data.decode("utf-8")
    assert "Exceeded" in budget_html

    # Analysis API
    analysis = client.get("/api/analysis?month_a=2026-11&month_b=2026-12").get_json()
    assert analysis["has_data"] is True
    assert analysis["highest_category"]["name"] == "Shopping"


def test_prediction_methodology_progression_and_no_db_mutation(app, client):
    register_and_login(client, "Forecast User", "forecast@example.com")
    with app.app_context():
        cats = {c["name"]: c["id"] for c in get_categories()}

    # 0 months -> insufficient_empty
    p0 = client.get("/api/prediction").get_json()
    assert p0["status"] == "insufficient_empty"

    # 1 month -> single_month
    client.post("/income/add", data={"amount": "30000", "source": "Salary", "income_date": "2026-09-01", "description": "Sep"})
    client.post("/expenses/add", data={"amount": "5000", "category_id": str(cats["Food"]), "expense_date": "2026-09-10", "payment_method": "UPI", "description": "Sep Food"})
    p1 = client.get("/api/prediction").get_json()
    assert p1["status"] == "single_month"
    assert p1["predicted_total"] == 5000.0

    # 2 months -> exact (0.6 * Current) + (0.4 * Previous)
    client.post("/income/add", data={"amount": "30000", "source": "Salary", "income_date": "2026-10-01", "description": "Oct"})
    client.post("/expenses/add", data={"amount": "7000", "category_id": str(cats["Food"]), "expense_date": "2026-10-10", "payment_method": "UPI", "description": "Oct Food"})
    p2 = client.get("/api/prediction").get_json()
    assert p2["status"] == "weighted_baseline"
    # (0.6 * 7000) + (0.4 * 5000) = 4200 + 2000 = 6200
    assert p2["predicted_total"] == 6200.0
    assert p2["target_label"] == "November 2026"

    # 4+ months -> Scikit-learn ML model evaluation
    client.post("/expenses/add", data={"amount": "8000", "category_id": str(cats["Food"]), "expense_date": "2026-11-10", "payment_method": "UPI", "description": "Nov Food"})
    client.post("/expenses/add", data={"amount": "9000", "category_id": str(cats["Food"]), "expense_date": "2026-12-10", "payment_method": "UPI", "description": "Dec Food"})

    p4 = client.get("/api/prediction").get_json()
    assert p4["status"] == "ml_scikit_learn"
    assert p4["months_available"] == 4
    assert p4["predicted_total"] > 0
    assert round(sum(c["predicted"] for c in p4["category_predictions"]), 2) == p4["predicted_total"]

    # Confirm predicted expenses were NEVER saved into expenses table
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    exp_count = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
    conn.close()
    assert exp_count == 4


def test_demo_account_insights_profile_settings(client):
    res = client.post("/demo-login", follow_redirects=True)
    assert res.status_code == 200
    assert b"Home Dashboard" in res.data

    for path in ["/income", "/expenses", "/analysis", "/budget", "/prediction", "/insights", "/profile", "/settings"]:
        page = client.get(path)
        assert page.status_code == 200, f"Failed loading {path}"

    csv_res = client.get("/settings/export-csv")
    assert csv_res.status_code == 200
    assert b"Type,Date,Category / Source" in csv_res.data

    # Test edit profile & update preferences
    prof_res = client.post(
        "/profile",
        data={"full_name": "Aarav S.", "email": "demo@finzo.in", "phone": "+919876543210"},
        follow_redirects=True,
    )
    assert prof_res.status_code == 200
    assert b"Aarav S." in prof_res.data

    pref_res = client.post(
        "/settings",
        data={
            "action": "preferences",
            "currency": "₹",
            "alert_threshold": "75",
            "notify_budget_warning": "on",
            "notify_budget_exceeded": "on",
        },
        follow_redirects=True,
    )
    assert pref_res.status_code == 200
    assert b"Account &amp; notification preferences saved" in pref_res.data or b"preferences saved" in pref_res.data

    # Test edit income & edit expense
    inc_add = client.post(
        "/income/add",
        data={"amount": "1000", "source": "Bonus", "income_date": "2026-12-10", "description": "Temp bonus"},
        follow_redirects=True,
    )
    assert b"Temp bonus" in inc_add.data

    # Static Chart.js bundle served properly
    chart_res = client.get("/static/js/chart.umd.min.js")
    assert chart_res.status_code == 200
    assert len(chart_res.data) > 50_000


def test_dynamic_sample_data_generation_and_duplicate_guard(app, client):
    register_and_login(client, "Dynamic User", "dynamic@example.com")

    # Verify button no longer uses fixed ₹30,000/mo wording and modal exists
    settings_html = client.get("/settings").data.decode("utf-8")
    assert "Load Sample Employee Data</button>" in settings_html or "Load Sample Employee Data" in settings_html
    assert "Load Sample Employee Data (₹30,000/mo)" not in settings_html
    assert 'id="loadSampleModal"' in settings_html

    # Reject invalid incomes before creating any records
    for bad_val in ["", "notanumber", "-15000", "500"]:
        bad_res = client.post(
            "/settings",
            data={"action": "load_sample", "monthly_income": bad_val},
            follow_redirects=True,
        )
        assert bad_res.status_code == 200
        conn = sqlite3.connect(app.config["DATABASE_PATH"])
        cnt = conn.execute("SELECT COUNT(*) FROM expenses").fetchone()[0]
        conn.close()
        assert cnt == 0

    # Generate realistic sample dataset for ₹25,000/month
    res_25k = client.post(
        "/settings",
        data={"action": "load_sample", "monthly_income": "25000"},
        follow_redirects=True,
    )
    assert res_25k.status_code == 200
    assert b"25,000" in res_25k.data

    dash_25k = client.get("/api/dashboard").get_json()
    assert dash_25k["total_income"] == 25000.0
    assert 0 < dash_25k["total_expenses"] < 25000.0
    assert dash_25k["remaining_balance"] == round(25000.0 - dash_25k["total_expenses"], 2)
    assert dash_25k["total_savings"] == dash_25k["remaining_balance"]

    cat_map = {c["name"]: c["amount"] for c in dash_25k["category_breakdown"]}
    for required_cat in ["Food", "Shopping", "Transportation", "Rent", "Entertainment", "Education", "Bills"]:
        assert cat_map[required_cat] > 0

    pred_25k = client.get("/api/prediction").get_json()
    assert pred_25k["status"] == "ml_scikit_learn"
    assert pred_25k["months_available"] == 6
    assert pred_25k["predicted_total"] > 0

    # Duplicate load without confirm_replace is blocked without duplicating records
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    uid = conn.execute("SELECT id FROM users WHERE email = 'dynamic@example.com'").fetchone()[0]
    inc_before = conn.execute("SELECT COUNT(*) FROM income WHERE user_id = ?", (uid,)).fetchone()[0]
    exp_before = conn.execute("SELECT COUNT(*) FROM expenses WHERE user_id = ?", (uid,)).fetchone()[0]
    conn.close()

    dup_res = client.post(
        "/settings",
        data={"action": "load_sample", "monthly_income": "50000"},
        follow_redirects=True,
    )
    assert b"prevent duplicate" in dup_res.data.lower()
    dash_still_25k = client.get("/api/dashboard").get_json()
    assert dash_still_25k["total_income"] == 25000.0

    # Confirmed replacement regenerates cleanly at ₹50,000 without duplicating row counts
    res_50k = client.post(
        "/settings",
        data={"action": "load_sample", "monthly_income": "50000", "confirm_replace": "on"},
        follow_redirects=True,
    )
    assert res_50k.status_code == 200
    dash_50k = client.get("/api/dashboard").get_json()
    assert dash_50k["total_income"] == 50000.0
    assert dash_50k["total_expenses"] > dash_25k["total_expenses"]

    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    inc_after = conn.execute("SELECT COUNT(*) FROM income WHERE user_id = ?", (uid,)).fetchone()[0]
    exp_after = conn.execute("SELECT COUNT(*) FROM expenses WHERE user_id = ?", (uid,)).fetchone()[0]
    conn.close()
    assert inc_after == inc_before
    assert exp_after == exp_before

    # Confirm second user remains completely isolated
    client.get("/logout", follow_redirects=True)
    register_and_login(client, "Isolated User", "isolated@example.com")
    isolated_dash = client.get("/api/dashboard").get_json()
    assert isolated_dash["total_income"] == 0.0
    assert isolated_dash["total_expenses"] == 0.0
