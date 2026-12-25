from flask import Blueprint, jsonify, render_template, request

from services.analytics_service import get_spending_analysis
from services.auth_service import get_current_user, login_required


analysis_bp = Blueprint("analysis", __name__)


@analysis_bp.route("/analysis")
@login_required
def index():
    user = get_current_user()
    month_a = request.args.get("month_a")
    month_b = request.args.get("month_b")
    analysis = get_spending_analysis(user["id"], month_a=month_a, month_b=month_b)
    return render_template("app/analysis.html", active_nav="analysis", analysis=analysis)


@analysis_bp.route("/api/analysis")
@login_required
def api_analysis():
    user = get_current_user()
    month_a = request.args.get("month_a")
    month_b = request.args.get("month_b")
    analysis = get_spending_analysis(user["id"], month_a=month_a, month_b=month_b)
    return jsonify(analysis)
