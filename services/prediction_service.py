import json
from datetime import date
import numpy as np
from sklearn.linear_model import LinearRegression, Ridge

from database.db import get_db
from services.analytics_service import build_user_financial_frames
from services.finance_service import MONTH_NAMES


def _next_month_year(ym: str):
    yr, mo = map(int, ym.split("-"))
    if mo == 12:
        return 1, yr + 1
    return mo + 1, yr


def _ym_label(ym: str) -> str:
    yr, mo = map(int, ym.split("-"))
    return f"{MONTH_NAMES[mo - 1][:3]} {yr}"


def _weighted_baseline(curr_val: float, prev_val: float) -> float:
    """Exact baseline formula: (0.6 * Current Month) + (0.4 * Previous Month)."""
    return max(0.0, round(0.6 * float(curr_val) + 0.4 * float(prev_val), 2))


def _fit_sklearn_series_forecast(values: np.ndarray, model_type: str = "ridge") -> float:
    """
    Forecast the next step of a monthly spending series using Scikit-learn.
    Uses time index plus lagged 2-month rolling signal when enough points exist.
    """
    n = len(values)
    if n == 0:
        return 0.0
    if n == 1:
        return max(0.0, round(float(values[0]), 2))
    if np.allclose(values, values[0]):
        return max(0.0, round(float(values[0]), 2))

    X = np.arange(n, dtype=float).reshape(-1, 1)
    y = values.astype(float)

    if model_type == "linear":
        model = LinearRegression()
    else:
        model = Ridge(alpha=1.5)

    model.fit(X, y)
    pred = float(model.predict(np.array([[float(n)]]))[0])

    # Guard against wild negative or runaway linear extrapolation on noisy short series
    hist_max = float(np.max(y))
    hist_mean = float(np.mean(y))
    upper_cap = max(hist_max * 1.5, hist_mean * 1.75, 100.0)
    pred = max(0.0, min(pred, upper_cap))
    return round(pred, 2)


def _evaluate_models_walk_forward(totals: np.ndarray):
    """
    Compare walk-forward backtest MAE across Weighted Baseline, LinearRegression, and Ridge
    for histories with >= 4 monthly observations.
    """
    n = len(totals)
    errors = {"weighted": [], "linear": [], "ridge": []}

    for t in range(2, n):
        actual = float(totals[t])
        hist = totals[:t]

        w_pred = _weighted_baseline(hist[-1], hist[-2])
        errors["weighted"].append(abs(actual - w_pred))

        if t >= 3:
            l_pred = _fit_sklearn_series_forecast(hist, "linear")
            r_pred = _fit_sklearn_series_forecast(hist, "ridge")
            errors["linear"].append(abs(actual - l_pred))
            errors["ridge"].append(abs(actual - r_pred))

    mae_scores = {
        k: round(float(np.mean(v)), 2) if v else None
        for k, v in errors.items()
    }

    ml_candidates = {k: mae_scores[k] for k in ("ridge", "linear") if mae_scores[k] is not None}
    best_ml = min(ml_candidates, key=ml_candidates.get) if ml_candidates else "ridge"
    return best_ml, mae_scores


def _log_prediction_snapshot(
    user_id: int,
    target_month: int,
    target_year: int,
    methodology: str,
    predicted_total: float,
    expected_income: float,
    category_predictions: list,
    model_details: dict,
):
    """Record prediction run in prediction_history only (never in expenses)."""
    db = get_db()
    latest = db.execute(
        """
        SELECT methodology, predicted_total, expected_income
        FROM prediction_history
        WHERE user_id = ? AND target_month = ? AND target_year = ?
        ORDER BY id DESC LIMIT 1
        """,
        (user_id, target_month, target_year),
    ).fetchone()

    if (
        latest
        and latest["methodology"] == methodology
        and abs(float(latest["predicted_total"]) - predicted_total) < 0.01
        and abs(float(latest["expected_income"]) - expected_income) < 0.01
    ):
        return

    db.execute(
        """
        INSERT INTO prediction_history (
            user_id, target_month, target_year, methodology,
            predicted_total, expected_income, category_predictions_json, model_details_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            user_id,
            target_month,
            target_year,
            methodology,
            predicted_total,
            expected_income,
            json.dumps(category_predictions),
            json.dumps(model_details),
        ),
    )
    db.commit()


def generate_future_prediction(user_id: int):
    """
    Generate the complete Next-Month Expense Prediction Report strictly from user_id's
    actual historical expenses and income. Never writes predictions into expenses.
    """
    summary_df, pivot_df, _, categories = build_user_financial_frames(user_id)

    # Filter strictly to months that have actual expense records
    expense_months_df = summary_df[summary_df["expenses"] > 0].copy() if not summary_df.empty else summary_df
    n_expense_months = len(expense_months_df)

    if n_expense_months == 0:
        today = date.today()
        nxt_m = 1 if today.month == 12 else today.month + 1
        nxt_y = today.year + 1 if today.month == 12 else today.year
        return {
            "status": "insufficient_empty",
            "months_available": 0,
            "target_month": nxt_m,
            "target_year": nxt_y,
            "target_label": f"{MONTH_NAMES[nxt_m - 1]} {nxt_y}",
            "methodology_title": "Insufficient Historical Data",
            "methodology_badge": "No Data",
            "explanation": (
                "FINZO requires recorded monthly expense transactions before predicting next month's expenditure. "
                "Add actual expenses in Expense Management to activate trend forecasting."
            ),
            "limitations": "Zero expense months are currently available for your account.",
            "categories": categories,
            "category_predictions": [],
            "behaviour_analysis": {
                "increasing": [],
                "decreasing": [],
                "unusually_high": [],
                "overspending_habits": [],
                "pattern_summary": "No historical spending pattern detected yet.",
            },
            "recommendations": [
                "Record your monthly salary in Income Management and daily spending in Expense Management to unlock forecasts."
            ],
            "history_series": [],
        }

    exp_yms = expense_months_df["ym"].tolist()
    current_ym = exp_yms[-1]
    previous_ym = exp_yms[-2] if n_expense_months >= 2 else None
    target_month, target_year = _next_month_year(current_ym)
    target_label = f"{MONTH_NAMES[target_month - 1]} {target_year}"

    current_row = expense_months_df.iloc[-1]
    current_total = round(float(current_row["expenses"]), 2)
    previous_total = round(float(expense_months_df.iloc[-2]["expenses"]), 2) if previous_ym else 0.0

    # Expected next-month income from actual income history
    income_months_df = summary_df[summary_df["income"] > 0]
    if not income_months_df.empty:
        recent_incomes = income_months_df["income"].tail(3).values
        expected_income = round(float(np.mean(recent_incomes)), 2)
        income_basis = f"Average of your latest {len(recent_incomes)} income-active month(s)"
    else:
        expected_income = 0.0
        income_basis = "No income records found yet"

    exp_pivot = pivot_df.loc[exp_yms]
    cat_names = [c["name"] for c in categories]

    # Select forecasting methodology strictly by historical depth
    if n_expense_months == 1:
        status = "single_month"
        methodology_title = "Single-Month Baseline Projection"
        methodology_badge = "1 Month Available (Limited)"
        explanation = (
            f"Only 1 month of expense records ({_ym_label(current_ym)}) is available. "
            "FINZO uses that month's actual category breakdown as an initial baseline estimate without extrapolating a trend."
        )
        limitations = (
            "With only 1 month of history, month-over-month changes cannot be measured. "
            "Add at least 2 months of expenses for weighted trend forecasting, and 4+ months for Scikit-learn ML evaluation."
        )
        model_details = {"mode": "single_month", "months_used": exp_yms}

    elif n_expense_months in (2, 3):
        status = "weighted_baseline"
        methodology_title = "Weighted Historical Trend Baseline (0.6 / 0.4)"
        methodology_badge = f"{n_expense_months} Months • Baseline Formula"
        explanation = (
            f"Calculated per category using the historical weighted moving average: "
            f"Predicted Expense = (0.6 × {_ym_label(current_ym)} Expense) + (0.4 × {_ym_label(previous_ym)} Expense). "
            "Recent spending carries 60% weight while the prior month stabilizes short-term spikes with 40% weight."
        )
        limitations = (
            f"Only {n_expense_months} months of expense history are available, so this is a qualified weighted estimation method "
            "rather than a trained machine learning model. Scikit-learn regression models activate automatically once 4+ months of history are recorded."
        )
        model_details = {
            "mode": "weighted_baseline",
            "formula": "0.6 * current + 0.4 * previous",
            "months_used": exp_yms,
        }
    else:
        status = "ml_scikit_learn"
        totals_arr = expense_months_df["expenses"].values.astype(float)
        best_ml, mae_scores = _evaluate_models_walk_forward(totals_arr)
        ml_label = "Scikit-learn Ridge Regression" if best_ml == "ridge" else "Scikit-learn Linear Regression"
        methodology_title = f"{ml_label} (Evaluated vs Baseline)"
        methodology_badge = f"{n_expense_months} Months • Scikit-learn ML"
        explanation = (
            f"Trained and evaluated Scikit-learn models (Ridge Regression and Linear Regression) alongside the 0.6/0.4 weighted baseline "
            f"using walk-forward validation across your {n_expense_months} active months. "
            f"{ml_label} achieved a backtest MAE of {mae_scores.get(best_ml)} and was applied per category to forecast {target_label}."
        )
        limitations = (
            "Forecasts reflect historical spending trajectories and assume no sudden unrecorded lifestyle or salary shifts. "
            "Predictions remain clearly separated from actual expenses."
        )
        model_details = {
            "mode": "ml_scikit_learn",
            "selected_model": best_ml,
            "mae_scores": mae_scores,
            "months_used": exp_yms,
        }

    # Compute category-wise predictions & behaviour analysis
    category_predictions = []
    increasing_cats = []
    decreasing_cats = []
    unusually_high_cats = []
    overspending_habits = []

    # Fetch user's budgets for target or current month to check budget exceedance risk
    db = get_db()
    budget_rows = db.execute(
        """
        SELECT category_id, amount_limit FROM budgets
        WHERE user_id = ? AND month = ? AND year = ?
        """,
        (user_id, int(current_ym.split("-")[1]), int(current_ym.split("-")[0])),
    ).fetchall()
    budget_map = {r["category_id"]: float(r["amount_limit"]) for r in budget_rows if r["category_id"] is not None}
    overall_budget_row = next((r for r in budget_rows if r["category_id"] is None), None)
    overall_budget_limit = float(overall_budget_row["amount_limit"]) if overall_budget_row else None

    for cat in categories:
        name = cat["name"]
        series = exp_pivot[name].values.astype(float)
        curr_val = round(float(series[-1]), 2)
        prev_val = round(float(series[-2]), 2) if n_expense_months >= 2 else 0.0
        hist_avg = round(float(np.mean(series)), 2)
        hist_std = float(np.std(series)) if len(series) > 1 else 0.0

        weighted_ref = _weighted_baseline(curr_val, prev_val) if n_expense_months >= 2 else curr_val
        if status == "single_month":
            pred_val = curr_val
        elif status == "weighted_baseline":
            pred_val = weighted_ref
        else:
            pred_val = _fit_sklearn_series_forecast(series, model_details["selected_model"])

        delta_vs_curr = round(pred_val - curr_val, 2)
        mom_diff = round(curr_val - prev_val, 2) if previous_ym else 0.0
        mom_pct = (
            round((mom_diff / prev_val) * 100, 1)
            if previous_ym and prev_val > 0
            else (100.0 if previous_ym and curr_val > 0 else 0.0)
        )

        trend_dir = "stable"
        if previous_ym:
            if mom_diff > max(100.0, prev_val * 0.08):
                trend_dir = "increasing"
                increasing_cats.append({"name": name, "diff": mom_diff, "pct": mom_pct, "current": curr_val, "predicted": pred_val})
            elif mom_diff < -max(100.0, prev_val * 0.08):
                trend_dir = "decreasing"
                decreasing_cats.append({"name": name, "diff": mom_diff, "pct": mom_pct, "current": curr_val, "predicted": pred_val})

        # Detect unusually high expenditure (either >=30% of current total or > mean + 1 std when > 500)
        share_pct = round((curr_val / current_total) * 100, 1) if current_total > 0 else 0.0
        is_spike = n_expense_months >= 3 and hist_std > 0 and curr_val > (hist_avg + hist_std) and curr_val > 500
        if (share_pct >= 30.0 and not cat["is_essential"]) or is_spike or (share_pct >= 38.0):
            unusually_high_cats.append(
                {
                    "name": name,
                    "current": curr_val,
                    "hist_avg": hist_avg,
                    "share_pct": share_pct,
                    "reason": "Significant spike above historical average" if is_spike else f"Accounts for {share_pct}% of monthly expenses",
                }
            )

        # Detect possible overspending habits (non-essential rising > 15% or exceeding category budget)
        cat_limit = budget_map.get(cat["id"])
        if cat_limit and cat_limit > 0 and pred_val > cat_limit:
            overspending_habits.append(
                f"Predicted {name} expenditure ({pred_val:,.2f}) risks exceeding your configured category limit ({cat_limit:,.2f})."
            )
        elif not cat["is_essential"] and trend_dir == "increasing" and mom_pct >= 15:
            overspending_habits.append(
                f"Discretionary spending in {name} jumped by {mom_pct}% compared to {_ym_label(previous_ym)}."
            )

        category_predictions.append(
            {
                "category_id": cat["id"],
                "name": name,
                "color": cat["color"],
                "is_essential": bool(cat["is_essential"]),
                "previous_actual": prev_val,
                "current_actual": curr_val,
                "predicted": pred_val,
                "weighted_baseline_ref": weighted_ref,
                "delta_vs_current": delta_vs_curr,
                "mom_diff": mom_diff,
                "mom_pct": mom_pct,
                "trend": trend_dir,
                "share_of_predicted_pct": 0.0,  # filled right after total sum
            }
        )

    predicted_total = round(sum(c["predicted"] for c in category_predictions), 2)
    weighted_total_ref = round(sum(c["weighted_baseline_ref"] for c in category_predictions), 2)
    for c in category_predictions:
        c["share_of_predicted_pct"] = (
            round((c["predicted"] / predicted_total) * 100, 1) if predicted_total > 0 else 0.0
        )

    expected_balance = round(expected_income - predicted_total, 2)
    expected_savings = round(max(expected_balance, 0.0), 2)
    expected_savings_pct = (
        round((expected_savings / expected_income) * 100, 1) if expected_income > 0 else 0.0
    )

    change_vs_current = round(predicted_total - current_total, 2)
    change_vs_current_pct = (
        round((change_vs_current / current_total) * 100, 1) if current_total > 0 else 0.0
    )

    if overall_budget_limit and overall_budget_limit > 0 and predicted_total > overall_budget_limit:
        overspending_habits.append(
            f"Projected total expenditure ({predicted_total:,.2f}) exceeds your overall monthly budget limit ({overall_budget_limit:,.2f})."
        )

    if previous_ym:
        tot_mom = current_total - previous_total
        if tot_mom > 0:
            pattern_summary = (
                f"Overall spending rose by {tot_mom:,.2f} from {_ym_label(previous_ym)} to {_ym_label(current_ym)}."
            )
        elif tot_mom < 0:
            pattern_summary = (
                f"Overall spending decreased by {abs(tot_mom):,.2f} from {_ym_label(previous_ym)} to {_ym_label(current_ym)}."
            )
        else:
            pattern_summary = f"Overall spending remained steady between {_ym_label(previous_ym)} and {_ym_label(current_ym)}."
    else:
        pattern_summary = f"Baseline captured from {_ym_label(current_ym)} expenses."

    # Build personalized recommendations based strictly on calculated outcomes
    recommendations = []
    if increasing_cats:
        top_inc = max(increasing_cats, key=lambda x: x["diff"])
        cut_target = round(top_inc["predicted"] * 0.15, 2)
        recommendations.append(
            f"Control rising {top_inc['name']} costs (+{top_inc['pct']}%): trimming 15% next month can save {cut_target:,.2f}."
        )
    discretionary_preds = [c for c in category_predictions if not c["is_essential"] and c["predicted"] > 0]
    if discretionary_preds:
        top_disc = max(discretionary_preds, key=lambda x: x["predicted"])
        recommendations.append(
            f"Prioritize trimming discretionary spending in {top_disc['name']} (projected at {top_disc['predicted']:,.2f}) before fixed bills."
        )
    if expected_income > 0 and expected_savings_pct < 20.0:
        recommendations.append(
            f"Your projected savings rate is {expected_savings_pct}%. Target at least 20% savings by capping variable expenses below {round(expected_income * 0.80, 2):,.2f}."
        )
    elif expected_income > 0:
        recommendations.append(
            f"Projected savings rate is {expected_savings_pct}%. Consider moving {expected_savings:,.2f} into a dedicated savings goal early in the month."
        )
    if overall_budget_limit and predicted_total > overall_budget_limit:
        recommendations.append(
            f"Predicted expenses exceed your budget by {predicted_total - overall_budget_limit:,.2f}. Adjust category limits in Budget Management now."
        )
    if unusually_high_cats:
        hi = unusually_high_cats[0]
        recommendations.append(
            f"Monitor {hi['name']} closely—it shows unusually high outlay ({hi['share_of_predicted_pct'] if 'share_of_predicted_pct' in hi else hi['share_pct']}% share)."
        )
    if not recommendations:
        recommendations.append("Keep tracking daily expenses consistently to sharpen next month's forecast accuracy.")

    # Historical chart series + predicted next point
    history_series = [
        {
            "label": row["label"],
            "ym": row["ym"],
            "actual_expense": round(float(row["expenses"]), 2),
            "actual_income": round(float(row["income"]), 2),
            "is_predicted": False,
        }
        for _, row in expense_months_df.tail(6).iterrows()
    ]

    _log_prediction_snapshot(
        user_id,
        target_month,
        target_year,
        methodology_title,
        predicted_total,
        expected_income,
        category_predictions,
        model_details,
    )

    return {
        "status": status,
        "months_available": n_expense_months,
        "previous_ym": previous_ym,
        "previous_label": _ym_label(previous_ym) if previous_ym else "N/A",
        "current_ym": current_ym,
        "current_label": _ym_label(current_ym),
        "target_month": target_month,
        "target_year": target_year,
        "target_label": target_label,
        "methodology_title": methodology_title,
        "methodology_badge": methodology_badge,
        "explanation": explanation,
        "limitations": limitations,
        "model_details": model_details,
        "previous_total": previous_total,
        "current_total": current_total,
        "predicted_total": predicted_total,
        "weighted_total_ref": weighted_total_ref,
        "change_vs_current": change_vs_current,
        "change_vs_current_pct": change_vs_current_pct,
        "expected_income": expected_income,
        "income_basis": income_basis,
        "expected_balance": expected_balance,
        "expected_savings": expected_savings,
        "expected_savings_pct": expected_savings_pct,
        "category_predictions": category_predictions,
        "behaviour_analysis": {
            "increasing": increasing_cats,
            "decreasing": decreasing_cats,
            "unusually_high": unusually_high_cats,
            "overspending_habits": overspending_habits,
            "pattern_summary": pattern_summary,
        },
        "recommendations": recommendations,
        "history_series": history_series,
    }
