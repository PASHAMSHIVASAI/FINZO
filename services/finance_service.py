from datetime import date, datetime
from database.db import get_categories, get_db


INCOME_SOURCES = [
    "Salary",
    "Freelance",
    "Bonus",
    "Business",
    "Investment",
    "Rental",
    "Gift",
    "Other",
]

PAYMENT_METHODS = [
    "UPI",
    "Debit Card",
    "Credit Card",
    "Cash",
    "Net Banking",
    "Wallet",
    "Other",
]

MONTH_NAMES = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def parse_positive_amount(raw_amount):
    """Validate and round a positive monetary amount."""
    try:
        value = float(raw_amount)
    except (TypeError, ValueError):
        return None, "Please enter a valid numeric amount."
    if value <= 0 or value > 100_000_000:
        return None, "Amount must be greater than zero."
    return round(value, 2), None


def parse_iso_date(raw_date: str):
    """Validate YYYY-MM-DD date string."""
    cleaned = (raw_date or "").strip()
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
        return cleaned, None
    except ValueError:
        return None, "Please enter a valid date (YYYY-MM-DD)."


def normalize_month_year(month=None, year=None):
    """Normalize month (1-12) and year, defaulting to current month/year."""
    today = date.today()
    try:
        m = int(month) if month is not None and str(month).strip() != "" else today.month
    except (TypeError, ValueError):
        m = today.month
    try:
        y = int(year) if year is not None and str(year).strip() != "" else today.year
    except (TypeError, ValueError):
        y = today.year

    if not (1 <= m <= 12):
        m = today.month
    if not (2000 <= y <= 2100):
        y = today.year
    return m, y


def month_prefix(month: int, year: int) -> str:
    return f"{year:04d}-{month:02d}"


def add_income(user_id: int, amount, source: str, income_date: str, description: str = ""):
    """Insert an income record scoped to user_id."""
    val, err = parse_positive_amount(amount)
    if err:
        return None, err
    dt, err = parse_iso_date(income_date)
    if err:
        return None, err
    src = (source or "").strip()
    if not src:
        return None, "Income source is required."
    desc = (description or "").strip()[:250]

    db = get_db()
    cur = db.execute(
        """
        INSERT INTO income (user_id, amount, source, income_date, description)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, val, src, dt, desc),
    )
    db.commit()
    return get_income_by_id(user_id, cur.lastrowid), None


def get_income_by_id(user_id: int, income_id: int):
    db = get_db()
    row = db.execute(
        "SELECT * FROM income WHERE id = ? AND user_id = ?",
        (income_id, user_id),
    ).fetchone()
    return dict(row) if row else None


def update_income(user_id: int, income_id: int, amount, source: str, income_date: str, description: str = ""):
    """Update an income record belonging strictly to user_id."""
    if not get_income_by_id(user_id, income_id):
        return None, "Income record not found."
    val, err = parse_positive_amount(amount)
    if err:
        return None, err
    dt, err = parse_iso_date(income_date)
    if err:
        return None, err
    src = (source or "").strip()
    if not src:
        return None, "Income source is required."
    desc = (description or "").strip()[:250]

    db = get_db()
    db.execute(
        """
        UPDATE income
        SET amount = ?, source = ?, income_date = ?, description = ?
        WHERE id = ? AND user_id = ?
        """,
        (val, src, dt, desc, income_id, user_id),
    )
    db.commit()
    return get_income_by_id(user_id, income_id), None


def delete_income(user_id: int, income_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM income WHERE id = ? AND user_id = ?", (income_id, user_id))
    db.commit()
    return cur.rowcount > 0


def list_income(user_id: int, month=None, year=None, source: str = None, search: str = None):
    """List income records for user_id with optional month/year, source, and text filters."""
    db = get_db()
    clauses = ["user_id = ?"]
    params = [user_id]

    if month and year:
        clauses.append("income_date LIKE ?")
        params.append(f"{month_prefix(int(month), int(year))}%")
    elif year:
        clauses.append("income_date LIKE ?")
        params.append(f"{int(year):04d}-%")

    if source:
        clauses.append("source = ?")
        params.append(source.strip())

    if search:
        q = f"%{search.strip()}%"
        clauses.append("(description LIKE ? OR source LIKE ?)")
        params.extend([q, q])

    sql = f"SELECT * FROM income WHERE {' AND '.join(clauses)} ORDER BY income_date DESC, id DESC"
    rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def add_expense(
    user_id: int,
    amount,
    category_id: int,
    expense_date: str,
    description: str = "",
    payment_method: str = "UPI",
):
    """Insert an expense record scoped to user_id."""
    val, err = parse_positive_amount(amount)
    if err:
        return None, err
    dt, err = parse_iso_date(expense_date)
    if err:
        return None, err

    db = get_db()
    cat = db.execute("SELECT id FROM categories WHERE id = ?", (category_id,)).fetchone()
    if not cat:
        return None, "Please select a valid expense category."

    pm = (payment_method or "UPI").strip() or "UPI"
    desc = (description or "").strip()[:250]

    cur = db.execute(
        """
        INSERT INTO expenses (user_id, category_id, amount, expense_date, description, payment_method)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (user_id, category_id, val, dt, desc, pm),
    )
    db.commit()
    return get_expense_by_id(user_id, cur.lastrowid), None


def get_expense_by_id(user_id: int, expense_id: int):
    db = get_db()
    row = db.execute(
        """
        SELECT e.*, c.name AS category_name, c.color AS category_color
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        WHERE e.id = ? AND e.user_id = ?
        """,
        (expense_id, user_id),
    ).fetchone()
    return dict(row) if row else None


def update_expense(
    user_id: int,
    expense_id: int,
    amount,
    category_id: int,
    expense_date: str,
    description: str = "",
    payment_method: str = "UPI",
):
    """Update an expense record belonging strictly to user_id."""
    if not get_expense_by_id(user_id, expense_id):
        return None, "Expense record not found."
    val, err = parse_positive_amount(amount)
    if err:
        return None, err
    dt, err = parse_iso_date(expense_date)
    if err:
        return None, err

    db = get_db()
    cat = db.execute("SELECT id FROM categories WHERE id = ?", (category_id,)).fetchone()
    if not cat:
        return None, "Please select a valid expense category."

    pm = (payment_method or "UPI").strip() or "UPI"
    desc = (description or "").strip()[:250]

    db.execute(
        """
        UPDATE expenses
        SET amount = ?, category_id = ?, expense_date = ?, description = ?, payment_method = ?
        WHERE id = ? AND user_id = ?
        """,
        (val, category_id, dt, desc, pm, expense_id, user_id),
    )
    db.commit()
    return get_expense_by_id(user_id, expense_id), None


def delete_expense(user_id: int, expense_id: int) -> bool:
    db = get_db()
    cur = db.execute("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, user_id))
    db.commit()
    return cur.rowcount > 0


def list_expenses(
    user_id: int,
    month=None,
    year=None,
    exact_date: str = None,
    category_id=None,
    search: str = None,
    payment_method: str = None,
):
    """List expense records for user_id with date, month, category, payment method, and search filters."""
    db = get_db()
    clauses = ["e.user_id = ?"]
    params = [user_id]

    if exact_date:
        clauses.append("e.expense_date = ?")
        params.append(exact_date.strip())
    elif month and year:
        clauses.append("e.expense_date LIKE ?")
        params.append(f"{month_prefix(int(month), int(year))}%")
    elif year:
        clauses.append("e.expense_date LIKE ?")
        params.append(f"{int(year):04d}-%")

    if category_id:
        clauses.append("e.category_id = ?")
        params.append(int(category_id))

    if payment_method:
        clauses.append("e.payment_method = ?")
        params.append(payment_method.strip())

    if search:
        q = f"%{search.strip()}%"
        clauses.append("(e.description LIKE ? OR c.name LIKE ? OR e.payment_method LIKE ?)")
        params.extend([q, q, q])

    sql = f"""
        SELECT e.*, c.name AS category_name, c.color AS category_color
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        WHERE {' AND '.join(clauses)}
        ORDER BY e.expense_date DESC, e.id DESC
    """
    rows = db.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def get_available_years(user_id: int):
    """Return sorted list of years relevant to the user's transactions plus current year."""
    db = get_db()
    current_year = date.today().year
    years = {current_year, current_year - 1}
    rows = db.execute(
        """
        SELECT DISTINCT CAST(substr(income_date, 1, 4) AS INTEGER) AS yr FROM income WHERE user_id = ?
        UNION
        SELECT DISTINCT CAST(substr(expense_date, 1, 4) AS INTEGER) AS yr FROM expenses WHERE user_id = ?
        """,
        (user_id, user_id),
    ).fetchall()
    for row in rows:
        if row["yr"]:
            years.add(int(row["yr"]))
    return sorted(years, reverse=True)


def get_monthly_dashboard_data(user_id: int, month: int, year: int):
    """
    Compute actual financial metrics strictly for ONE selected month and year.
    Contains zero future prediction figures.
    """
    db = get_db()
    prefix = f"{month_prefix(month, year)}%"

    inc_row = db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM income WHERE user_id = ? AND income_date LIKE ?",
        (user_id, prefix),
    ).fetchone()
    exp_row = db.execute(
        "SELECT COALESCE(SUM(amount), 0) AS total, COUNT(*) AS cnt FROM expenses WHERE user_id = ? AND expense_date LIKE ?",
        (user_id, prefix),
    ).fetchone()

    total_income = round(float(inc_row["total"]), 2)
    total_expenses = round(float(exp_row["total"]), 2)
    remaining_balance = round(total_income - total_expenses, 2)
    total_savings = round(max(remaining_balance, 0.0), 2)
    savings_percentage = round((total_savings / total_income) * 100, 1) if total_income > 0 else 0.0

    cat_rows = db.execute(
        """
        SELECT c.id, c.name, c.color, c.sort_order,
               COALESCE(SUM(e.amount), 0) AS total_spent,
               COUNT(e.id) AS tx_count
        FROM categories c
        LEFT JOIN expenses e
            ON e.category_id = c.id
           AND e.user_id = ?
           AND e.expense_date LIKE ?
        GROUP BY c.id, c.name, c.color, c.sort_order
        ORDER BY c.sort_order ASC
        """,
        (user_id, prefix),
    ).fetchall()

    category_breakdown = []
    for row in cat_rows:
        amt = round(float(row["total_spent"]), 2)
        pct = round((amt / total_expenses) * 100, 1) if total_expenses > 0 else 0.0
        category_breakdown.append(
            {
                "category_id": row["id"],
                "name": row["name"],
                "color": row["color"],
                "amount": amt,
                "percentage": pct,
                "tx_count": int(row["tx_count"]),
            }
        )

    recent_rows = db.execute(
        """
        SELECT id, 'expense' AS tx_type, amount, expense_date AS tx_date,
               description, payment_method AS detail,
               (SELECT name FROM categories WHERE id = expenses.category_id) AS label,
               (SELECT color FROM categories WHERE id = expenses.category_id) AS badge_color
        FROM expenses
        WHERE user_id = ? AND expense_date LIKE ?
        UNION ALL
        SELECT id, 'income' AS tx_type, amount, income_date AS tx_date,
               description, source AS detail,
               source AS label,
               '#059669' AS badge_color
        FROM income
        WHERE user_id = ? AND income_date LIKE ?
        ORDER BY tx_date DESC, id DESC
        LIMIT 12
        """,
        (user_id, prefix, user_id, prefix),
    ).fetchall()

    recent_transactions = [dict(r) for r in recent_rows]

    return {
        "month": month,
        "year": year,
        "month_name": MONTH_NAMES[month - 1],
        "period_label": f"{MONTH_NAMES[month - 1]} {year}",
        "total_income": total_income,
        "total_expenses": total_expenses,
        "remaining_balance": remaining_balance,
        "total_savings": total_savings,
        "savings_percentage": savings_percentage,
        "income_count": int(inc_row["cnt"]),
        "expense_count": int(exp_row["cnt"]),
        "category_breakdown": category_breakdown,
        "recent_transactions": recent_transactions,
        "categories": get_categories(),
    }
