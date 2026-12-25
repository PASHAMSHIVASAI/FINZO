PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT UNIQUE,
    phone TEXT UNIQUE,
    password_hash TEXT NOT NULL,
    currency TEXT NOT NULL DEFAULT '₹',
    alert_threshold INTEGER NOT NULL DEFAULT 80,
    notify_budget_warning INTEGER NOT NULL DEFAULT 1,
    notify_budget_exceeded INTEGER NOT NULL DEFAULT 1,
    notify_overspending INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    color TEXT NOT NULL,
    icon TEXT NOT NULL,
    is_essential INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS income (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK(amount > 0),
    source TEXT NOT NULL,
    income_date TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category_id INTEGER NOT NULL,
    amount REAL NOT NULL CHECK(amount > 0),
    expense_date TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    payment_method TEXT NOT NULL DEFAULT 'UPI',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES categories(id)
);

CREATE TABLE IF NOT EXISTS budgets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    category_id INTEGER,
    month INTEGER NOT NULL CHECK(month BETWEEN 1 AND 12),
    year INTEGER NOT NULL CHECK(year BETWEEN 2000 AND 2100),
    amount_limit REAL NOT NULL CHECK(amount_limit >= 0),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS prediction_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    target_month INTEGER NOT NULL CHECK(target_month BETWEEN 1 AND 12),
    target_year INTEGER NOT NULL CHECK(target_year BETWEEN 2000 AND 2100),
    methodology TEXT NOT NULL,
    predicted_total REAL NOT NULL,
    expected_income REAL NOT NULL,
    category_predictions_json TEXT NOT NULL,
    model_details_json TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    token TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_overall_unique
    ON budgets(user_id, month, year) WHERE category_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS idx_budgets_category_unique
    ON budgets(user_id, category_id, month, year) WHERE category_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_income_user_date
    ON income(user_id, income_date);

CREATE INDEX IF NOT EXISTS idx_expenses_user_date
    ON expenses(user_id, expense_date);

CREATE INDEX IF NOT EXISTS idx_expenses_user_cat
    ON expenses(user_id, category_id);

CREATE INDEX IF NOT EXISTS idx_budgets_user_period
    ON budgets(user_id, year, month);

CREATE INDEX IF NOT EXISTS idx_prediction_user_target
    ON prediction_history(user_id, target_year, target_month);
