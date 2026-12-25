from database.db import get_categories, get_db
from services.finance_service import MONTH_NAMES, month_prefix


def save_budgets(user_id: int, month: int, year: int, overall_limit, category_limits: dict):
    """
    Create or update overall and category-wise monthly budgets for user_id.
    category_limits maps str(category_id) or int(category_id) -> numeric limit.
    """
    db = get_db()

    def _upsert(category_id, raw_val):
        if raw_val is None or str(raw_val).strip() == "":
            # Remove existing limit if cleared
            if category_id is None:
                db.execute(
                    "DELETE FROM budgets WHERE user_id = ? AND category_id IS NULL AND month = ? AND year = ?",
                    (user_id, month, year),
                )
            else:
                db.execute(
                    "DELETE FROM budgets WHERE user_id = ? AND category_id = ? AND month = ? AND year = ?",
                    (user_id, category_id, month, year),
                )
            return

        try:
            limit_val = round(float(raw_val), 2)
        except (TypeError, ValueError):
            raise ValueError("Budget limits must be valid numbers.")
        if limit_val < 0:
            raise ValueError("Budget limits cannot be negative.")

        if category_id is None:
            existing = db.execute(
                "SELECT id FROM budgets WHERE user_id = ? AND category_id IS NULL AND month = ? AND year = ?",
                (user_id, month, year),
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE budgets SET amount_limit = ?, updated_at = datetime('now') WHERE id = ?",
                    (limit_val, existing["id"]),
                )
            else:
                db.execute(
                    "INSERT INTO budgets (user_id, category_id, month, year, amount_limit) VALUES (?, NULL, ?, ?, ?)",
                    (user_id, month, year, limit_val),
                )
        else:
            existing = db.execute(
                "SELECT id FROM budgets WHERE user_id = ? AND category_id = ? AND month = ? AND year = ?",
                (user_id, category_id, month, year),
            ).fetchone()
            if existing:
                db.execute(
                    "UPDATE budgets SET amount_limit = ?, updated_at = datetime('now') WHERE id = ?",
                    (limit_val, existing["id"]),
                )
            else:
                db.execute(
                    "INSERT INTO budgets (user_id, category_id, month, year, amount_limit) VALUES (?, ?, ?, ?, ?)",
                    (user_id, category_id, month, year, limit_val),
                )

    try:
        _upsert(None, overall_limit)
        for cat in get_categories():
            cid = cat["id"]
            val = category_limits.get(str(cid), category_limits.get(cid))
            _upsert(cid, val)
        db.commit()
        return True, None
    except ValueError as exc:
        db.rollback()
        return False, str(exc)


def copy_previous_month_budgets(user_id: int, target_month: int, target_year: int) -> bool:
    """Copy budgets from the immediately preceding month into target_month/target_year."""
    prev_m = 12 if target_month == 1 else target_month - 1
    prev_y = target_year - 1 if target_month == 1 else target_year

    db = get_db()
    rows = db.execute(
        "SELECT category_id, amount_limit FROM budgets WHERE user_id = ? AND month = ? AND year = ?",
        (user_id, prev_m, prev_y),
    ).fetchall()
    if not rows:
        return False

    overall_limit = None
    cat_limits = {}
    for r in rows:
        if r["category_id"] is None:
            overall_limit = r["amount_limit"]
        else:
            cat_limits[r["category_id"]] = r["amount_limit"]

    ok, _ = save_budgets(user_id, target_month, target_year, overall_limit, cat_limits)
    return ok


def get_budget_status(user_id: int, month: int, year: int, alert_threshold: int = 80):
    """
    Calculate actual monthly spending vs configured budgets and emit threshold/exceeded alerts.
    """
    db = get_db()
    prefix = f"{month_prefix(month, year)}%"

    spent_total = float(
        db.execute(
            "SELECT COALESCE(SUM(amount), 0) AS total FROM expenses WHERE user_id = ? AND expense_date LIKE ?",
            (user_id, prefix),
        ).fetchone()["total"]
    )
    spent_total = round(spent_total, 2)

    budget_rows = db.execute(
        "SELECT category_id, amount_limit FROM budgets WHERE user_id = ? AND month = ? AND year = ?",
        (user_id, month, year),
    ).fetchall()
    overall_limit = None
    cat_limit_map = {}
    for row in budget_rows:
        if row["category_id"] is None:
            overall_limit = round(float(row["amount_limit"]), 2)
        else:
            cat_limit_map[int(row["category_id"])] = round(float(row["amount_limit"]), 2)

    cat_rows = db.execute(
        """
        SELECT c.id, c.name, c.color, c.sort_order,
               COALESCE(SUM(e.amount), 0) AS spent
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

    alerts = []
    category_budgets = []
    allocated_sum = 0.0

    for row in cat_rows:
        cid = int(row["id"])
        spent = round(float(row["spent"]), 2)
        limit_val = cat_limit_map.get(cid)

        if limit_val is not None and limit_val > 0:
            allocated_sum += limit_val
            remaining = round(limit_val - spent, 2)
            utilization = round((spent / limit_val) * 100, 1)
            if utilization > 100:
                status = "exceeded"
                alerts.append(
                    {
                        "level": "danger",
                        "scope": row["name"],
                        "message": f"{row['name']} spending ({utilization}%) has exceeded your budget limit by {abs(remaining):,.2f}.",
                    }
                )
            elif utilization >= alert_threshold:
                status = "warning"
                alerts.append(
                    {
                        "level": "warning",
                        "scope": row["name"],
                        "message": f"{row['name']} spending has reached {utilization}% of your monthly limit.",
                    }
                )
            else:
                status = "healthy"
        else:
            remaining = None
            utilization = 0.0
            status = "unset"

        category_budgets.append(
            {
                "category_id": cid,
                "name": row["name"],
                "color": row["color"],
                "spent": spent,
                "limit": limit_val,
                "remaining": remaining,
                "utilization_pct": utilization,
                "bar_pct": min(utilization, 100.0),
                "status": status,
            }
        )

    if overall_limit is not None and overall_limit > 0:
        overall_remaining = round(overall_limit - spent_total, 2)
        overall_utilization = round((spent_total / overall_limit) * 100, 1)
        if overall_utilization > 100:
            overall_status = "exceeded"
            alerts.insert(
                0,
                {
                    "level": "danger",
                    "scope": "Overall Monthly Budget",
                    "message": f"Total monthly expenses have exceeded your overall budget ({overall_utilization}%).",
                },
            )
        elif overall_utilization >= alert_threshold:
            overall_status = "warning"
            alerts.insert(
                0,
                {
                    "level": "warning",
                    "scope": "Overall Monthly Budget",
                    "message": f"You have utilized {overall_utilization}% of your overall monthly budget.",
                },
            )
        else:
            overall_status = "healthy"
    else:
        overall_remaining = None
        overall_utilization = 0.0
        overall_status = "unset"

    return {
        "month": month,
        "year": year,
        "month_name": MONTH_NAMES[month - 1],
        "period_label": f"{MONTH_NAMES[month - 1]} {year}",
        "overall_limit": overall_limit,
        "overall_spent": spent_total,
        "overall_remaining": overall_remaining,
        "overall_utilization_pct": overall_utilization,
        "overall_bar_pct": min(overall_utilization, 100.0),
        "overall_status": overall_status,
        "allocated_category_sum": round(allocated_sum, 2),
        "category_budgets": category_budgets,
        "alerts": alerts,
        "alert_threshold": alert_threshold,
    }
