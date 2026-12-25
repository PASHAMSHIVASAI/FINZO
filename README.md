# FINZO – Smart Personal Finance and Spending Pattern Analyzer

FINZO is a full-stack personal financial management, spending pattern analysis, and expense forecasting web application built with **Flask**, **SQLite**, **Pandas**, **NumPy**, **Scikit-learn**, and **Chart.js**.

## Key Features

- **Landing Page & Authentication**: Professional FinTech landing page, secure registration (email or phone), password hashing, session-based authentication, password recovery, and strict per-user SQLite data isolation.
- **Home Dashboard (Selected Month Only)**: Displays strictly actual income, expenses, remaining balance, savings, savings percentage, Chart.js Pie & Bar charts, recent transactions, and monthly summary for one selected month/year—with zero future predictions mixed in.
- **Income & Expense Management**: Full CRUD management across 9 canonical categories (`Food`, `Shopping`, `Transportation`, `Rent`, `Entertainment`, `Education`, `Bills`, `Healthcare`, `Other`) with payment method tracking, search, and date/month/category filtering.
- **Spending Analysis**: Powered by Pandas & NumPy for highest/lowest category detection, category share percentages, income vs. expenses, monthly savings trends, and two-month habit shift comparisons.
- **Budget Management**: Overall monthly expenditure caps and category-wise limits with progress bars and approaching/exceeded alerts.
- **Future Prediction (Dedicated Page)**: Separate forecasting page combining the `(0.6 × Current) + (0.4 × Previous)` historical trend baseline (2–3 months) and Scikit-learn (`Ridge` / `LinearRegression`) walk-forward model evaluation (4+ months), complete with behavioural signals, next-month financial report, and personalized recommendations.
- **Financial Insights, Profile & Settings**: Deterministic data-driven financial observations, profile management, password change, notification preferences, CSV export, and an optional ₹30,000/month sample employee dataset loader.

## Setup & Run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000` in your browser.

## Run Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```
