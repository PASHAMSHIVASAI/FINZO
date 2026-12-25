from flask import Blueprint, jsonify, render_template

from services.auth_service import get_current_user, login_required
from services.prediction_service import generate_future_prediction


prediction_bp = Blueprint("prediction", __name__)


@prediction_bp.route("/prediction")
@login_required
def index():
    """
    Dedicated Future Prediction page.
    Completely separate from Home Dashboard.
    """
    user = get_current_user()
    prediction = generate_future_prediction(user["id"])
    return render_template("app/prediction.html", active_nav="prediction", prediction=prediction)


@prediction_bp.route("/api/prediction")
@login_required
def api_prediction():
    user = get_current_user()
    prediction = generate_future_prediction(user["id"])
    return jsonify(prediction)
