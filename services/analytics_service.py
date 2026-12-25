from datetime import date
import numpy as np
import pandas as pd

from database.db import get_categories, get_db
from services.finance_service import MONTH_NAMES


def _format_ym_label(ym: str) -> str:
    year_s, month_s = ym.split("-")
    m_idx = int(month_s) - 1
    short_m = MONTH_NAMES[m_idx][:3]
    return f"{short_m} {year_s}"


def build_user_financial_frames(user_id: int):
    """
    Load a user's actual SQLite income and expense rows into Pandas DataFrames.

    Returns a tuple:
      (monthly_summary_df, category_pivot_df, raw_expenses_df, categories_list)
    where active months preserve chronological YYYY-MM order and all 9 categories
    have explicit numeric columns (0.0 when no spend in an active month).
    """
    db = get_db()
    categories = get_categories()
    cat_names = [c["name"] for c in categories]

    inc_rows = db.execute(
        "SELECT amount, source, income_date FROM income WHERE user_id = ? ORDER BY income_date ASC",
        (user_id,),
    ).fetchall()
    exp_rows = db.execute(
        """
        SELECT e.amount, e.expense_date, e.payment_method, c.name AS category_name, c.is_essential
        FROM expenses e
        JOIN categories c ON c.id = e.category_id
        WHERE e.user_id = ?
        ORDER BY e.expense_date ASC
        """,
        (user_id,),
    ).fetchall()

    inc_df = pd.DataFrame([dict(r) for r in inc_rows]) if inc_rows else pd.DataFrame(
        columns=["amount", "source", "income_date"]
    )
    exp_df = pd.DataFrame([dict(r) for r in exp_rows]) if exp_rows else pd.DataFrame(
        columns=["amount", "expense_date", "payment_method", "category_name", "is_essential"]
    )

    all_months = set()
    if not inc_df.empty:
        inc_df["amount"] = inc_df["amount"].astype(float)
        inc_df["ym"] = inc_df["income_date"].str.slice(0, 7)
        all_months.update(inc_df["ym"].unique().tolist())
    if not exp_df.empty:
        exp_df["amount"] = exp_df["amount"].astype(float)
        exp_df["ym"] = exp_df["expense_date"].str.slice(0, 7)
        all_months.update(exp_df["ym"].unique().tolist())

    sorted_months = sorted(all_months)
    if not sorted_months:
        empty_summary = pd.DataFrame(
            columns=["ym", "year", "month", "label", "income", "expenses", "balance", "savings", "savings_rate"]
        )
        empty_pivot = pd.DataFrame(columns=cat_names)
        return empty_summary, empty_pivot, exp_df, categories

    inc_by_m = inc_df.groupby("ym")["amount"].sum() if not inc_df.empty else pd.Series(dtype=float)
    exp_by_m = exp_df.groupby("ym")["amount"].sum() if not exp_df.empty else pd.Series(dtype=float)

    summary_records = []
    for ym in sorted_months:
        yr, mo = map(int, ym.split("-"))
        inc_val = round(float(inc_by_m.get(ym, 0.0)), 2)
        exp_val = round(float(exp_by_m.get(ym, 0.0)), 2)
        bal = round(inc_val - exp_val, 2)
        sav = round(max(bal, 0.0), 2)
        sav_rate = round((sav / inc_val) * 100, 1) if inc_val > 0 else 0.0
        summary_records.append(
            {
                "ym": ym,
                "year": yr,
                "month": mo,
                "label": _format_ym_label(ym),
                "income": inc_val,
                "expenses": exp_val,
                "balance": bal,
                "savings": sav,
                "savings_rate": sav_rate,
            }
        )
    monthly_summary_df = pd.DataFrame(summary_records)

    if not exp_df.empty:
        pivot = exp_df.pivot_table(
            index="ym", columns="category_name", values="amount", aggfunc="sum", fill_value=0.0
        )
    else:
        pivot = pd.DataFrame(index=sorted_months)

    pivot = pivot.reindex(index=sorted_months, columns=cat_names, fill_value=0.0).astype(float)
    return monthly_summary_df, pivot, exp_df, categories


def get_spending_analysis(user_id: int, month_a: str = None, month_b: str = None):
    """
    Generate comprehensive spending pattern analytics and two-month comparisons
    using Pandas and NumPy strictly from the user's SQLite records.
    """
    summary_df, pivot_df, exp_df, categories = build_user_financial_frames(user_id)
    cat_meta = {c["name"]: c for c in categories}

    if summary_df.empty:
        return {
            "has_data": False,
            "months": [],
            "month_a": None,
            "month_b": None,
            "total_income_all": 0.0,
            "total_expenses_all": 0.0,
            "total_savings_all": 0.0,
            "avg_monthly_expense": 0.0,
            "avg_savings_rate": 0.0,
            "highest_category": None,
            "lowest_category": None,
            "zero_spend_categories": [c["name"] for c in categories],
            "category_totals": [],
            "monthly_series": [],
            "comparison": None,
            "habit_changes": [],
        }

    available_months = [
        {"ym": row["ym"], "label": row["label"]}
        for _, row in summary_df.sort_values("ym", ascending=False).iterrows()
    ]
    valid_yms = [m["ym"] for m in available_months]

    # Default comparison: latest active month (B) vs previous active month (A)
    selected_b = month_b if month_b in valid_yms else valid_yms[0]
    if month_a in valid_yms:
        selected_a = month_a
    else:
        selected_a = valid_yms[1] if len(valid_yms) > 1 else valid_yms[0]

    total_income_all = round(float(summary_df["income"].sum()), 2)
    total_expenses_all = round(float(summary_df["expenses"].sum()), 2)
    total_savings_all = round(float(summary_df["savings"].sum()), 2)

    expense_active_months = summary_df[summary_df["expenses"] > 0]
    avg_monthly_expense = (
        round(float(np.mean(expense_active_months["expenses"].values)), 2)
        if not expense_active_months.empty
        else 0.0
    )
    income_active_months = summary_df[summary_df["income"] > 0]
    avg_savings_rate = (
        round(float(np.mean(income_active_months["savings_rate"].values)), 1)
        if not income_active_months.empty
        else 0.0
    )

    # Category totals across all recorded expenses (or scoped to selected_b for current snapshot + overall)
    overall_cat_sums = pivot_df.sum(axis=0)
    category_totals = []
    for cat in categories:
        name = cat["name"]
        amt = round(float(overall_cat_sums.get(name, 0.0)), 2)
        pct = round((amt / total_expenses_all) * 100, 1) if total_expenses_all > 0 else 0.0
        category_totals.append(
            {
                "name": name,
                "color": cat["color"],
                "is_essential": bool(cat["is_essential"]),
                "amount": amt,
                "percentage": pct,
            }
        )

    nonzero_cats = [c for c in category_totals if c["amount"] > 0]
    zero_cats = [c["name"] for c in category_totals if c["amount"] == 0]
    highest_category = max(nonzero_cats, key=lambda x: x["amount"]) if nonzero_cats else None
    lowest_category = min(nonzero_cats, key=lambda x: x["amount"]) if nonzero_cats else None

    # Monthly series for line & bar charts
    monthly_series = summary_df.to_dict(orient="records")

    # Compare Month A vs Month B
    row_a = summary_df[summary_df["ym"] == selected_a].iloc[0]
    row_b = summary_df[summary_df["ym"] == selected_b].iloc[0]

    cats_a = pivot_df.loc[selected_a]
    cats_b = pivot_df.loc[selected_b]

    cat_comparison = []
    habit_changes = []
    for cat in categories:
        name = cat["name"]
        val_a = round(float(cats_a.get(name, 0.0)), 2)
        val_b = round(float(cats_b.get(name, 0.0)), 2)
        diff = round(val_b - val_a, 2)
        if val_a > 0:
            pct_change = round(((val_b - val_a) / val_a) * 100, 1)
        elif val_b > 0:
            pct_change = 100.0
        else:
            pct_change = 0.0

        cat_comparison.append(
            {
                "name": name,
                "color": cat["color"],
                "month_a_amount": val_a,
                "month_b_amount": val_b,
                "diff": diff,
                "pct_change": pct_change,
            }
        )

        if selected_a != selected_b and abs(diff) >= 100:
            direction = "increased" if diff > 0 else "decreased"
            habit_changes.append(
                {
                    "category": name,
                    "direction": direction,
                    "diff": diff,
                    "abs_diff": abs(diff),
                    "pct_change": pct_change,
                    "month_a_amount": val_a,
                    "month_b_amount": val_b,
                }
            )

    habit_changes.sort(key=lambda x: x["abs_diff"], reverse=True)

    exp_diff = round(float(row_b["expenses"] - row_a["expenses"]), 2)
    exp_pct_diff = (
        round((exp_diff / float(row_a["expenses"])) * 100, 1)
        if float(row_a["expenses"]) > 0
        else (100.0 if float(row_b["expenses"]) > 0 else 0.0)
    )
    inc_diff = round(float(row_b["income"] - row_a["income"]), 2)
    sav_diff = round(float(row_b["savings"] - row_a["savings"]), 2)

    comparison = {
        "month_a": {"ym": selected_a, "label": row_a["label"], "income": float(row_a["income"]), "expenses": float(row_a["expenses"]), "savings": float(row_a["savings"]), "savings_rate": float(row_a["savings_rate"])},
        "month_b": {"ym": selected_b, "label": row_b["label"], "income": float(row_b["income"]), "expenses": float(row_b["expenses"]), "savings": float(row_b["savings"]), "savings_rate": float(row_b["savings_rate"])},
        "expense_diff": exp_diff,
        "expense_pct_diff": exp_pct_diff,
        "income_diff": inc_diff,
        "savings_diff": sav_diff,
        "categories": cat_comparison,
    }

    # Payment method distribution using Pandas
    payment_breakdown = []
    if not exp_df.empty:
        pm_series = exp_df.groupby("payment_method")["amount"].sum().sort_values(ascending=False)
        for pm_name, amt in pm_series.items():
            val = round(float(amt), 2)
            payment_breakdown.append(
                {
                    "method": pm_name,
                    "amount": val,
                    "percentage": round((val / total_expenses_all) * 100, 1) if total_expenses_all > 0 else 0.0,
                }
            )

    return {
        "has_data": True,
        "months": available_months,
        "month_a": selected_a,
        "month_b": selected_b,
        "total_income_all": total_income_all,
        "total_expenses_all": total_expenses_all,
        "total_savings_all": total_savings_all,
        "avg_monthly_expense": avg_monthly_expense,
        "avg_savings_rate": avg_savings_rate,
        "highest_category": highest_category,
        "lowest_category": lowest_category,
        "zero_spend_categories": zero_cats,
        "category_totals": category_totals,
        "monthly_series": monthly_series,
        "comparison": comparison,
        "habit_changes": habit_changes,
        "payment_breakdown": payment_breakdown,
    }
