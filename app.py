from flask import Flask
from config import Config
from database.db import close_db, init_db
from routes.account import account_bp
from routes.analysis import analysis_bp
from routes.budget import budget_bp
from routes.dashboard import dashboard_bp
from routes.expenses import expenses_bp
from routes.income import income_bp
from routes.insights import insights_bp
from routes.prediction import prediction_bp
from routes.public import public_bp
from services.auth_service import get_current_user


def _format_indian_int(n: int) -> str:
    s = str(n)
    if len(s) <= 3:
        return s
    last3 = s[-3:]
    rest = s[:-3]
    groups = []
    while len(rest) > 2:
        groups.append(rest[-2:])
        rest = rest[:-2]
    if rest:
        groups.append(rest)
    return ",".join(reversed(groups)) + "," + last3


def format_currency(amount, symbol="₹"):
    """Format monetary values cleanly with Indian grouping for ₹ and standard grouping otherwise."""
    try:
        val = float(amount)
    except (TypeError, ValueError):
        return f"{symbol}0"
    sign = "-" if val < 0 else ""
    abs_val = round(abs(val), 2)
    whole = int(abs_val)
    frac = round(abs_val - whole, 2)
    whole_str = _format_indian_int(whole) if symbol == "₹" else f"{whole:,}"
    if frac > 0.001:
        formatted = f"{whole_str}.{int(round(frac * 100)):02d}"
    else:
        formatted = whole_str
    return f"{sign}{symbol}{formatted}"


def create_app(config_class=Config):
    """Create and configure the FINZO Flask application."""
    app = Flask(__name__)
    app.config.from_object(config_class)

    init_db(app)
    app.teardown_appcontext(close_db)

    app.register_blueprint(public_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(income_bp)
    app.register_blueprint(expenses_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(budget_bp)
    app.register_blueprint(prediction_bp)
    app.register_blueprint(insights_bp)
    app.register_blueprint(account_bp)

    app.jinja_env.filters["money"] = format_currency

    @app.context_processor
    def inject_user():
        user = get_current_user()
        currency = user["currency"] if user else "₹"
        return {"current_user": user, "currency": currency}

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
