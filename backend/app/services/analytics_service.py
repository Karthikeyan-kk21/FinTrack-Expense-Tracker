from datetime import date
from decimal import Decimal
from dateutil.relativedelta import relativedelta
from sqlalchemy import func, extract
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models.transaction import Transaction
from app.models.category import Category
from app.models.budget import Budget
from app.models.savings import SavingsGoal


def get_dashboard_summary(user_id: str):
    today = date.today()
    current_month = today.month
    current_year = today.year

    lifetime_income = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "income",
    ).scalar()))

    lifetime_expense = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
    ).scalar()))

    lifetime_balance = lifetime_income - lifetime_expense

    curr_income = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "income",
        extract("month", Transaction.transaction_date) == current_month,
        extract("year", Transaction.transaction_date) == current_year,
    ).scalar()))

    curr_expense = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
        extract("month", Transaction.transaction_date) == current_month,
        extract("year", Transaction.transaction_date) == current_year,
    ).scalar()))

    curr_savings = curr_income - curr_expense
    savings_rate = round(float(curr_savings / curr_income * 100), 1) if curr_income > 0 else 0.0

    first_of_month = date(current_year, current_month, 1)
    prev_month_date = first_of_month - relativedelta(months=1)

    prev_income = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "income",
        extract("month", Transaction.transaction_date) == prev_month_date.month,
        extract("year", Transaction.transaction_date) == prev_month_date.year,
    ).scalar()))

    prev_expense = Decimal(str(db.session.query(func.coalesce(func.sum(Transaction.amount), 0)).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
        extract("month", Transaction.transaction_date) == prev_month_date.month,
        extract("year", Transaction.transaction_date) == prev_month_date.year,
    ).scalar()))

    income_change_pct = round(float((curr_income - prev_income) / prev_income * 100), 1) if prev_income > 0 else 0.0
    expense_change_pct = round(float((curr_expense - prev_expense) / prev_expense * 100), 1) if prev_expense > 0 else 0.0

    recent = Transaction.query.options(joinedload(Transaction.category)).filter_by(user_id=user_id).order_by(
        Transaction.transaction_date.desc(),
        Transaction.created_at.desc(),
    ).limit(5).all()

    total_budget_limit = Decimal(str(db.session.query(func.coalesce(func.sum(Budget.amount), 0)).filter(
        Budget.user_id == user_id,
        Budget.month == current_month,
        Budget.year == current_year,
    ).scalar()))

    savings_goals = SavingsGoal.query.filter_by(user_id=user_id).all()
    total_saved = sum((Decimal(str(g.current_amount)) for g in savings_goals), Decimal("0.00"))
    total_target = sum((Decimal(str(g.target_amount)) for g in savings_goals), Decimal("0.00"))

    return {
        "lifetime": {
            "total_balance": float(lifetime_balance),
            "total_income": float(lifetime_income),
            "total_expense": float(lifetime_expense),
        },
        "current_month": {
            "month": current_month,
            "year": current_year,
            "income": float(curr_income),
            "expense": float(curr_expense),
            "net_cashflow": float(curr_savings),
            "savings_rate": savings_rate,
            "income_change_pct": income_change_pct,
            "expense_change_pct": expense_change_pct,
        },
        "budget_summary": {
            "total_budgeted": float(total_budget_limit),
            "total_spent": float(curr_expense),
        },
        "savings_summary": {
            "total_saved": float(total_saved),
            "total_target": float(total_target),
            "active_goals_count": len(savings_goals),
            "goals": [g.to_dict() for g in savings_goals[:4]],
        },
        "recent_transactions": [t.to_dict() for t in recent],
    }, 200


def get_monthly_trends(user_id: str, months: int = 6):
    months = max(3, min(24, int(months or 6)))
    today = date.today()

    periods = []
    curr = date(today.year, today.month, 1)
    for i in range(months - 1, -1, -1):
        target_d = curr - relativedelta(months=i)
        periods.append((target_d.year, target_d.month, target_d.strftime("%b %Y")))

    earliest_date = curr - relativedelta(months=months - 1)

    records = db.session.query(
        extract("year", Transaction.transaction_date).label("year"),
        extract("month", Transaction.transaction_date).label("month"),
        Transaction.type,
        func.coalesce(func.sum(Transaction.amount), 0).label("total"),
    ).filter(
        Transaction.user_id == user_id,
        Transaction.transaction_date >= earliest_date,
    ).group_by(
        extract("year", Transaction.transaction_date),
        extract("month", Transaction.transaction_date),
        Transaction.type,
    ).all()

    data_map = {(int(r.year), int(r.month), r.type): Decimal(str(r.total)) for r in records}

    trends = []
    for yr, mo, label in periods:
        inc = data_map.get((yr, mo, "income"), Decimal("0.00"))
        exp = data_map.get((yr, mo, "expense"), Decimal("0.00"))
        sav = inc - exp
        trends.append({
            "label": label,
            "month": mo,
            "year": yr,
            "income": float(inc),
            "expense": float(exp),
            "savings": float(sav),
            "savings_rate": round(float(sav / inc * 100), 1) if inc > 0 else 0.0,
        })

    return {"trends": trends}, 200


def get_category_breakdown(user_id: str, month: int = None, year: int = None, category_type: str = "expense"):
    today = date.today()
    target_month = int(month) if month is not None else today.month
    target_year = int(year) if year is not None else today.year

    if not (1 <= target_month <= 12):
        return {"error": "Month must be between 1 and 12."}, 400
    if not (2000 <= target_year <= 2100):
        return {"error": "Year must be between 2000 and 2100."}, 400

    c_type = (category_type or "expense").strip().lower()
    if c_type not in ("income", "expense"):
        return {"error": "Category type must be 'income' or 'expense'."}, 400

    results = db.session.query(
        Category.id,
        Category.name,
        Category.icon,
        Category.color,
        func.coalesce(func.sum(Transaction.amount), 0).label("total_amount"),
    ).join(
        Transaction, Transaction.category_id == Category.id
    ).filter(
        Transaction.user_id == user_id,
        Transaction.type == c_type,
        extract("month", Transaction.transaction_date) == target_month,
        extract("year", Transaction.transaction_date) == target_year,
    ).group_by(
        Category.id, Category.name, Category.icon, Category.color
    ).order_by(
        func.sum(Transaction.amount).desc()
    ).all()

    total_sum = sum((Decimal(str(r.total_amount)) for r in results), Decimal("0.00"))

    breakdown = []
    for r in results:
        amount = Decimal(str(r.total_amount))
        pct = round(float(amount / total_sum * 100), 1) if total_sum > 0 else 0.0
        breakdown.append({
            "category_id": r.id,
            "category_name": r.name,
            "icon": r.icon,
            "color": r.color,
            "amount": float(amount),
            "percentage": pct,
        })

    return {
        "month": target_month,
        "year": target_year,
        "type": c_type,
        "total_amount": float(total_sum),
        "categories": breakdown,
    }, 200


def get_reports_analytics(user_id: str, year: int = None):
    today = date.today()
    target_year = int(year) if year is not None else today.year
    if not (2000 <= target_year <= 2100):
        return {"error": "Year must be between 2000 and 2100."}, 400

    records = db.session.query(
        extract("month", Transaction.transaction_date).label("month"),
        Transaction.type,
        func.coalesce(func.sum(Transaction.amount), 0).label("total"),
    ).filter(
        Transaction.user_id == user_id,
        extract("year", Transaction.transaction_date) == target_year,
    ).group_by(
        extract("month", Transaction.transaction_date),
        Transaction.type,
    ).all()

    data_map = {(int(r.month), r.type): Decimal(str(r.total)) for r in records}

    month_names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    monthly_data = []
    total_year_income = Decimal("0.00")
    total_year_expense = Decimal("0.00")

    for mo in range(1, 13):
        inc = data_map.get((mo, "income"), Decimal("0.00"))
        exp = data_map.get((mo, "expense"), Decimal("0.00"))
        total_year_income += inc
        total_year_expense += exp
        monthly_data.append({
            "month_num": mo,
            "month_name": month_names[mo - 1],
            "income": float(inc),
            "expense": float(exp),
            "net": float(inc - exp),
        })

    cat_records = db.session.query(
        Category.id,
        Category.name,
        Category.color,
        Category.icon,
        func.coalesce(func.sum(Transaction.amount), 0).label("total"),
    ).join(
        Transaction, Transaction.category_id == Category.id
    ).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
        extract("year", Transaction.transaction_date) == target_year,
    ).group_by(
        Category.id, Category.name, Category.color, Category.icon
    ).order_by(
        func.sum(Transaction.amount).desc()
    ).all()

    categories_distribution = []
    for c in cat_records:
        amt = Decimal(str(c.total))
        pct = round(float(amt / total_year_expense * 100), 1) if total_year_expense > 0 else 0.0
        categories_distribution.append({
            "category_id": c.id,
            "category_name": c.name,
            "color": c.color,
            "icon": c.icon,
            "amount": float(amt),
            "percentage": pct,
        })

    net_savings = total_year_income - total_year_expense
    savings_rate = round(float(net_savings / total_year_income * 100), 1) if total_year_income > 0 else 0.0

    return {
        "year": target_year,
        "summary": {
            "total_income": float(total_year_income),
            "total_expense": float(total_year_expense),
            "net_savings": float(net_savings),
            "savings_rate": savings_rate,
            "average_monthly_expense": round(float(total_year_expense / 12), 2),
            "average_monthly_income": round(float(total_year_income / 12), 2),
        },
        "monthly_cashflow": monthly_data,
        "category_distribution": categories_distribution,
    }, 200
