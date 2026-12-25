from flask import Blueprint, render_template

from services.auth_service import get_current_user, login_required
from services.insights_service import generate_financial_insights


insights_bp = Blueprint("insights", __name__)


@insights_bp.route("/insights")
@login_required
def index():
    user = get_current_user()
    insights = generate_financial_insights(user["id"], user)
    return render_template("app/insights.html", active_nav="insights", insights=insights)
