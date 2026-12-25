import math
from datetime import date
from werkzeug.security import generate_password_hash

from database.db import get_categories, get_db


MIN_SAMPLE_INCOME = 1000.0
MAX_SAMPLE_INCOME = 10_000_000.0


def _shift_month(year: int, month: int, delta_months: int):
    """Shift (year, month) by delta_months (can be negative)."""
    total = (year * 12 + (month - 1)) + delta_months
    new_year = total // 12
    new_month = (total % 12) + 1
    return new_year, new_month


def validate_sample_income(raw_income):
    """Validate user-entered monthly income for sample dataset generation."""
    if raw_income is None or str(raw_income).strip() == "":
        return None, "Please enter a monthly income amount."
    try:
        val = float(str(raw_income).replace(",", "").strip())
    except (TypeError, ValueError):
        return None, "Monthly income must be a valid number."
    if not math.isfinite(val):
        return None, "Please enter a finite monthly income amount."
    if val < MIN_SAMPLE_INCOME:
        return None, f"Monthly income must be at least {int(MIN_SAMPLE_INCOME):,}."
    if val > MAX_SAMPLE_INCOME:
        return None, f"Monthly income cannot exceed {int(MAX_SAMPLE_INCOME):,}."
    return round(val, 2), None


def _scale_amount(base_amt: float, scale: float) -> float:
    """Scale a base ₹30,000-anchored amount cleanly to the target monthly income."""
    scaled = base_amt * scale
    if scaled >= 500:
        return float(max(10, round(scaled / 10.0) * 10))
    return float(max(10, round(scaled)))


def user_has_financial_records(user_id: int) -> bool:
    """Return True if the user already has any income, expense, or budget rows."""
    db = get_db()
    row = db.execute(
        """
        SELECT (
            (SELECT COUNT(*) FROM income WHERE user_id = ?) +
            (SELECT COUNT(*) FROM expenses WHERE user_id = ?) +
            (SELECT COUNT(*) FROM budgets WHERE user_id = ?)
        ) AS total_rows
        """,
        (user_id, user_id, user_id),
    ).fetchone()
    return bool(row and row["total_rows"] > 0)


def populate_sample_employee_data(user_id: int, monthly_income: float = 30000.0, replace_existing: bool = False):
    """
    Populate 6 months of realistic salaried employee records scaled dynamically to
    `monthly_income`, distributed across Food, Shopping, Transportation, Rent,
    Entertainment, Education, Bills (plus Healthcare and Other), strictly scoped to `user_id`.
    """
    validated_income, err = validate_sample_income(monthly_income)
    if err:
        raise ValueError(err)

    db = get_db()
    if replace_existing:
        db.execute("DELETE FROM income WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM expenses WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM budgets WHERE user_id = ?", (user_id,))
        db.execute("DELETE FROM prediction_history WHERE user_id = ?", (user_id,))

    cats = {c["name"]: c["id"] for c in get_categories()}
    today = date.today()
    scale = validated_income / 30000.0

    # 6 monthly expense templates anchored at ₹30,000/mo (~74%-82% spend ratio)
    monthly_profiles = [
        # (offset, bonus_ratio, expense_items)
        (-5, 0.0, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 3600, "07", "Groceries and tiffin meals", "UPI"),
            ("Food", 1000, "19", "Weekend restaurant dining", "UPI"),
            ("Transportation", 1550, "10", "Metro & commute pass", "Debit Card"),
            ("Bills", 2050, "12", "Electricity, internet & mobile recharge", "UPI"),
            ("Shopping", 2400, "15", "Workwear & essentials", "Credit Card"),
            ("Entertainment", 1100, "21", "Movies & streaming", "UPI"),
            ("Education", 950, "18", "Online certification course", "Debit Card"),
            ("Healthcare", 600, "24", "Pharmacy & wellness", "Cash"),
            ("Other", 550, "26", "Household miscellaneous", "UPI"),
        ]),
        (-4, 0.05, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 3800, "08", "Supermarket groceries", "UPI"),
            ("Food", 1150, "20", "Team lunch & snacks", "UPI"),
            ("Transportation", 1650, "09", "Fuel & metro top-up", "Debit Card"),
            ("Bills", 2150, "11", "Power, Wi-Fi & mobile bill", "UPI"),
            ("Shopping", 2700, "16", "Shoes and accessories", "Credit Card"),
            ("Entertainment", 1250, "22", "Concert & OTT renewal", "UPI"),
            ("Education", 1100, "14", "Technical books", "Debit Card"),
            ("Healthcare", 500, "23", "Dental checkup", "UPI"),
            ("Other", 600, "27", "Gift & courier", "Cash"),
        ]),
        (-3, 0.0, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 3950, "06", "Monthly grocery basket", "UPI"),
            ("Food", 1250, "18", "Cafe and dinner outings", "UPI"),
            ("Transportation", 1700, "10", "Commute & cab rides", "UPI"),
            ("Bills", 2100, "12", "Utility & broadband bills", "Net Banking"),
            ("Shopping", 3100, "17", "Electronics accessories", "Credit Card"),
            ("Entertainment", 1300, "24", "Weekend outing", "UPI"),
            ("Education", 850, "15", "Workshop fee", "UPI"),
            ("Healthcare", 750, "21", "Lab tests & vitamins", "Debit Card"),
            ("Other", 550, "26", "Home supplies", "Cash"),
        ]),
        (-2, 0.06, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 4050, "05", "Groceries & fresh produce", "UPI"),
            ("Food", 1350, "19", "Dining out with friends", "UPI"),
            ("Transportation", 1800, "09", "Commute & weekend cab", "UPI"),
            ("Bills", 2200, "11", "Electricity, water & Wi-Fi", "UPI"),
            ("Shopping", 3400, "14", "Festive apparel shopping", "Credit Card"),
            ("Entertainment", 1450, "21", "Cinema & gaming", "Wallet"),
            ("Education", 1050, "16", "Skill course subscription", "Debit Card"),
            ("Healthcare", 650, "22", "Routine medicines", "UPI"),
            ("Other", 650, "25", "Personal care & misc", "Cash"),
        ]),
        (-1, 0.0, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 4100, "06", "Monthly grocery & milk", "UPI"),
            ("Food", 1400, "17", "Restaurants & coffee", "UPI"),
            ("Transportation", 1750, "10", "Metro card & fuel", "Debit Card"),
            ("Bills", 2250, "12", "Electricity & phone bills", "Net Banking"),
            ("Shopping", 3750, "15", "Home & wardrobe shopping", "Credit Card"),
            ("Entertainment", 1500, "20", "Movie night & streaming", "UPI"),
            ("Education", 950, "14", "Study materials", "UPI"),
            ("Healthcare", 550, "23", "Health checkup", "UPI"),
            ("Other", 600, "26", "Miscellaneous expenses", "Cash"),
        ]),
        (0, 0.0, [
            ("Rent", 8000, "02", "Monthly apartment rent", "Net Banking"),
            ("Food", 3900, "04", "Monthly groceries", "UPI"),
            ("Food", 1300, "10", "Dining & food delivery", "UPI"),
            ("Transportation", 1800, "06", "Commute & cab fares", "UPI"),
            ("Bills", 2200, "08", "Electricity, Wi-Fi & mobile", "Net Banking"),
            ("Shopping", 3800, "09", "Gadgets & apparel shopping", "Credit Card"),
            ("Entertainment", 1500, "12", "Movies & weekend leisure", "UPI"),
            ("Education", 1000, "07", "Online certification renewal", "Debit Card"),
            ("Healthcare", 600, "11", "Pharmacy & dental", "UPI"),
            ("Other", 500, "14", "Household errands", "Cash"),
        ]),
    ]

    for offset, bonus_ratio, expense_items in monthly_profiles:
        yr, mo = _shift_month(today.year, today.month, offset)
        ym = f"{yr:04d}-{mo:02d}"
        db.execute(
            """
            INSERT INTO income (user_id, amount, source, income_date, description)
            VALUES (?, ?, 'Salary', ?, ?)
            """,
            (user_id, validated_income, f"{ym}-01", "Monthly employee salary"),
        )
        if bonus_ratio > 0:
            bonus_amt = _scale_amount(30000.0 * bonus_ratio, scale)
            db.execute(
                """
                INSERT INTO income (user_id, amount, source, income_date, description)
                VALUES (?, ?, 'Bonus', ?, ?)
                """,
                (user_id, bonus_amt, f"{ym}-15", "Performance / freelance side income"),
            )

        for cat_name, base_amt, day_str, desc, pm in expense_items:
            amt = _scale_amount(base_amt, scale)
            day_num = min(int(day_str), 28)
            if offset == 0:
                day_num = min(day_num, max(1, today.day))
            exp_dt = f"{ym}-{day_num:02d}"
            db.execute(
                """
                INSERT INTO expenses (user_id, category_id, amount, expense_date, description, payment_method)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, cats[cat_name], amt, exp_dt, desc, pm),
            )

    # Set proportional budgets for the current month so Budget Management & Insights align with entered income
    cur_m, cur_y = today.month, today.year
    overall_budget = _scale_amount(25500.0, scale)
    db.execute(
        "INSERT INTO budgets (user_id, category_id, month, year, amount_limit) VALUES (?, NULL, ?, ?, ?)",
        (user_id, cur_m, cur_y, overall_budget),
    )
    cat_budgets_base = {
        "Rent": 8000.0,
        "Food": 5500.0,
        "Shopping": 3500.0,
        "Transportation": 2000.0,
        "Bills": 2400.0,
        "Entertainment": 1700.0,
        "Education": 1300.0,
        "Healthcare": 900.0,
        "Other": 800.0,
    }
    for cname, base_limit in cat_budgets_base.items():
        db.execute(
            "INSERT INTO budgets (user_id, category_id, month, year, amount_limit) VALUES (?, ?, ?, ?, ?)",
            (user_id, cats[cname], cur_m, cur_y, _scale_amount(base_limit, scale)),
        )

    db.commit()


def ensure_demo_user():
    """Ensure the optional demo employee account exists with seeded sample data."""
    db = get_db()
    demo_email = "demo@finzo.in"
    row = db.execute("SELECT id FROM users WHERE email = ?", (demo_email,)).fetchone()
    if row:
        return int(row["id"])

    cur = db.execute(
        """
        INSERT INTO users (full_name, email, phone, password_hash, currency)
        VALUES (?, ?, ?, ?, '₹')
        """,
        ("Aarav Sharma (Demo)", demo_email, "+919876543210", generate_password_hash("Demo@1234")),
    )
    db.commit()
    user_id = int(cur.lastrowid)
    populate_sample_employee_data(user_id, monthly_income=30000.0, replace_existing=False)
    return user_id
