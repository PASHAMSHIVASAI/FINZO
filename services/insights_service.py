from datetime import date
import numpy as np

from services.analytics_service import build_user_financial_frames
from services.budget_service import get_budget_status
from services.finance_service import MONTH_NAMES


def generate_financial_insights(user_id: int, user: dict):
    """
    Generate strictly data-driven financial observations and actionable recommendations
    computed from the user's real SQLite income, expenses, and budgets.
    """
    summary_df, pivot_df, exp_df, categories = build_user_financial_frames(user_id)
    currency = user.get("currency", "₹")
    threshold = int(user.get("alert_threshold", 80))

    if summary_df.empty:
        return {
            "has_data": False,
            "period_label": f"{MONTH_NAMES[date.today().month - 1]} {date.today().year}",
            "health_score": None,
            "observations": [],
            "suggestions": [
                {
                    "title": "Start Recording Income & Expenses",
                    "detail": "Add your monthly salary and daily expenses so FINZO can identify spending patterns and personalized savings opportunities.",
                    "impact": "Enables real-time analytics & ML predictions",
                }
            ],
            "metrics": {},
        }

    latest_row = summary_df.iloc[-1]
    latest_ym = latest_row["ym"]
    latest_year, latest_month = map(int, latest_ym.split("-"))
    latest_label = f"{MONTH_NAMES[latest_month - 1]} {latest_year}"
    latest_income = float(latest_row["income"])
    latest_expenses = float(latest_row["expenses"])
    latest_savings = float(latest_row["savings"])
    latest_savings_pct = float(latest_row["savings_rate"])

    observations = []
    suggestions = []

    # 1. Category dominance in latest active month
    latest_cats = pivot_df.loc[latest_ym]
    cat_meta = {c["name"]: c for c in categories}
    nonzero_latest = [(name, float(val)) for name, val in latest_cats.items() if float(val) > 0]

    highest_name = None
    highest_val = 0.0
    if nonzero_latest:
        highest_name, highest_val = max(nonzero_latest, key=lambda x: x[1])
        share = round((highest_val / latest_expenses) * 100, 1) if latest_expenses > 0 else 0.0
        observations.append(
            {
                "type": "info" if share < 35 else "warning",
                "category": "Top Category",
                "title": f"Your highest spending category is {highest_name}",
                "message": f"In {latest_label}, {highest_name} accounted for {currency}{highest_val:,.2f} ({share}% of your total spending).",
            }
        )

        # Essential vs Discretionary balance
        discretionary_total = sum(
            val for name, val in nonzero_latest if not cat_meta[name]["is_essential"]
        )
        disc_pct = round((discretionary_total / latest_expenses) * 100, 1) if latest_expenses > 0 else 0.0
        if disc_pct >= 30.0:
            observations.append(
                {
                    "type": "warning",
                    "category": "Spending Mix",
                    "title": f"Discretionary categories represent {disc_pct}% of spending",
                    "message": f"Non-essential categories (Shopping, Entertainment, Other) totaled {currency}{discretionary_total:,.2f} in {latest_label}.",
                }
            )
            save_15 = round(discretionary_total * 0.15, 2)
            suggestions.append(
                {
                    "title": "Trim Discretionary Outflows by 15%",
                    "detail": f"Reducing Shopping, Entertainment, and Other expenses by 15% from {currency}{discretionary_total:,.2f} frees up extra monthly savings.",
                    "impact": f"Save +{currency}{save_15:,.2f}/month",
                }
            )

    # 2. Month-over-Month comparisons when >= 2 months exist
    if len(summary_df) >= 2:
        prev_row = summary_df.iloc[-2]
        prev_ym = prev_row["ym"]
        prev_label = prev_row["label"]
        prev_expenses = float(prev_row["expenses"])
        prev_savings_pct = float(prev_row["savings_rate"])
        prev_cats = pivot_df.loc[prev_ym]

        # Savings percentage change
        sav_delta = round(latest_savings_pct - prev_savings_pct, 1)
        if sav_delta < -2.0:
            observations.append(
                {
                    "type": "danger",
                    "category": "Savings Trend",
                    "title": "Your savings percentage has decreased",
                    "message": f"Savings rate dropped from {prev_savings_pct}% in {prev_label} to {latest_savings_pct}% in {latest_label} ({sav_delta:+.1f}%).",
                }
            )
        elif sav_delta > 2.0:
            observations.append(
                {
                    "type": "success",
                    "category": "Savings Trend",
                    "title": "Your savings percentage improved",
                    "message": f"Great discipline—savings rate increased from {prev_savings_pct}% in {prev_label} to {latest_savings_pct}% in {latest_label} (+{sav_delta:.1f}%).",
                }
            )

        # Biggest MoM category increase
        cat_increases = []
        for cat in categories:
            cname = cat["name"]
            c_now = float(latest_cats.get(cname, 0.0))
            c_prev = float(prev_cats.get(cname, 0.0))
            diff = c_now - c_prev
            if diff > 100:
                pct = round((diff / c_prev) * 100, 1) if c_prev > 0 else 100.0
                cat_increases.append((cname, diff, pct, c_prev, c_now))

        if cat_increases:
            top_inc_name, top_inc_diff, top_inc_pct, c_prev, c_now = max(cat_increases, key=lambda x: x[1])
            observations.append(
                {
                    "type": "warning",
                    "category": "Pattern Shift",
                    "title": f"Your {top_inc_name} expenses have increased compared with {prev_label}",
                    "message": f"{top_inc_name} spending rose from {currency}{c_prev:,.2f} to {currency}{c_now:,.2f} (+{top_inc_pct}%).",
                }
            )
            if not cat_meta[top_inc_name]["is_essential"] or top_inc_pct >= 20:
                suggestions.append(
                    {
                        "title": f"Stabilize {top_inc_name} Spending",
                        "detail": f"Returning {top_inc_name} closer to {prev_label}'s level ({currency}{c_prev:,.2f}) avoids recurring cost creep.",
                        "impact": f"Potential saving of {currency}{top_inc_diff:,.2f}/month",
                    }
                )

        if prev_expenses > 0 and latest_expenses > prev_expenses * 1.1:
            observations.append(
                {
                    "type": "warning",
                    "category": "Total Spend",
                    "title": "Total monthly expenses expanded noticeably",
                    "message": f"Monthly expenditure grew by {currency}{latest_expenses - prev_expenses:,.2f} compared to {prev_label}.",
                }
            )

    # 3. Budget utilization alerts for latest month (respecting notification preferences)
    budget_info = get_budget_status(user_id, latest_month, latest_year, threshold)
    if budget_info["overall_status"] == "exceeded" and user.get("notify_budget_exceeded", 1):
        observations.append(
            {
                "type": "danger",
                "category": "Budget Alert",
                "title": "You have exceeded your monthly budget limit",
                "message": f"{latest_label} expenses ({currency}{budget_info['overall_spent']:,.2f}) exceeded your {currency}{budget_info['overall_limit']:,.2f} limit.",
            }
        )
    elif budget_info["overall_status"] == "warning" and user.get("notify_budget_warning", 1):
        observations.append(
            {
                "type": "warning",
                "category": "Budget Alert",
                "title": "You are approaching your monthly budget limit",
                "message": f"You have used {budget_info['overall_utilization_pct']}% of your {currency}{budget_info['overall_limit']:,.2f} budget for {latest_label}.",
            }
        )

    for cb in budget_info["category_budgets"]:
        if cb["status"] == "exceeded" and user.get("notify_budget_exceeded", 1):
            observations.append(
                {
                    "type": "danger",
                    "category": "Category Budget",
                    "title": f"{cb['name']} budget exceeded ({cb['utilization_pct']}%)",
                    "message": f"Spent {currency}{cb['spent']:,.2f} against a {currency}{cb['limit']:,.2f} limit in {latest_label}.",
                }
            )

    # 4. Savings benchmark observation & suggestion
    if latest_income > 0:
        if latest_expenses > latest_income:
            observations.append(
                {
                    "type": "danger",
                    "category": "Cashflow Deficit",
                    "title": "Expenses exceeded monthly income",
                    "message": f"In {latest_label}, expenses exceeded income by {currency}{latest_expenses - latest_income:,.2f}.",
                }
            )
            suggestions.append(
                {
                    "title": "Eliminate Monthly Deficit First",
                    "detail": f"Cut non-essential outlays by at least {currency}{latest_expenses - latest_income:,.2f} to restore positive monthly cashflow.",
                    "impact": "Balances monthly budget",
                }
            )
        elif latest_savings_pct < 20.0:
            gap = round((latest_income * 0.20) - latest_savings, 2)
            suggestions.append(
                {
                    "title": "Reach the 20% Savings Benchmark",
                    "detail": f"Your current savings rate is {latest_savings_pct}%. Trimming {currency}{gap:,.2f} in variable expenses reaches the 20% milestone.",
                    "impact": f"+{currency}{gap:,.2f} monthly savings",
                }
            )
        else:
            observations.append(
                {
                    "type": "success",
                    "category": "Savings Health",
                    "title": f"Healthy {latest_savings_pct}% savings rate in {latest_label}",
                    "message": f"You retained {currency}{latest_savings:,.2f} out of {currency}{latest_income:,.2f} earned.",
                }
            )

    if budget_info["overall_limit"] is None:
        suggestions.append(
            {
                "title": "Configure Monthly Budget Limits",
                "detail": "Set an overall monthly limit and category caps in Budget Management to receive automatic early warnings before overspending.",
                "impact": "Proactive overspend prevention",
            }
        )

    # Compute transparent Financial Health Score (0-100) from actual metrics
    score = 50
    if latest_income > 0:
        score += min(30, int(latest_savings_pct * 1.2))
        if latest_expenses > latest_income:
            score -= 25
    if budget_info["overall_status"] == "healthy":
        score += 15
    elif budget_info["overall_status"] == "exceeded":
        score -= 15
    if len(summary_df) >= 2 and latest_savings_pct >= float(summary_df.iloc[-2]["savings_rate"]):
        score += 5
    health_score = max(10, min(100, score))

    return {
        "has_data": True,
        "period_label": latest_label,
        "health_score": health_score,
        "observations": observations,
        "suggestions": suggestions,
        "metrics": {
            "latest_income": latest_income,
            "latest_expenses": latest_expenses,
            "latest_savings": latest_savings,
            "latest_savings_pct": latest_savings_pct,
            "highest_category": highest_name,
            "highest_amount": highest_val,
            "months_analyzed": len(summary_df),
        },
    }
