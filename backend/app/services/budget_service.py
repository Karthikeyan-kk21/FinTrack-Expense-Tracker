from datetime import date
from decimal import Decimal
from sqlalchemy import func, extract
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models.budget import Budget
from app.models.category import Category
from app.models.transaction import Transaction
from app.utils.validators import parse_decimal_amount


def _validate_period(month, year) -> tuple[int | None, int | None, str | None]:
    today = date.today()
    try:
        target_month = int(month) if month is not None else today.month
        target_year = int(year) if year is not None else today.year
    except (ValueError, TypeError):
        return None, None, "Invalid month or year specified."

    if not (1 <= target_month <= 12):
        return None, None, "Month must be between 1 and 12."
    if not (2000 <= target_year <= 2100):
        return None, None, "Year must be between 2000 and 2100."

    return target_month, target_year, None


def get_budgets(user_id: str, month: int = None, year: int = None):
    target_month, target_year, err = _validate_period(month, year)
    if err:
        return {"error": err}, 400

    budgets = Budget.query.options(joinedload(Budget.category)).filter_by(
        user_id=user_id,
        month=target_month,
        year=target_year,
    ).all()

    expense_sums = db.session.query(
        Transaction.category_id,
        func.coalesce(func.sum(Transaction.amount), 0).label("total_spent"),
    ).filter(
        Transaction.user_id == user_id,
        Transaction.type == "expense",
        extract("month", Transaction.transaction_date) == target_month,
        extract("year", Transaction.transaction_date) == target_year,
    ).group_by(Transaction.category_id).all()

    spent_map = {category_id: Decimal(str(total_spent)) for category_id, total_spent in expense_sums}

    total_budgeted = Decimal("0.00")
    total_spent_in_budgets = Decimal("0.00")
    budget_list = []

    for b in budgets:
        limit_amt = Decimal(str(b.amount))
        spent_amt = spent_map.get(b.category_id, Decimal("0.00"))
        remaining = max(Decimal("0.00"), limit_amt - spent_amt)
        pct = round(float(spent_amt / limit_amt * 100), 1) if limit_amt > 0 else 0.0
        is_exceeded = spent_amt > limit_amt
        over_amt = max(Decimal("0.00"), spent_amt - limit_amt)

        total_budgeted += limit_amt
        total_spent_in_budgets += spent_amt

        item = b.to_dict()
        item.update({
            "spent_amount": float(spent_amt),
            "remaining_amount": float(remaining),
            "percentage_used": pct,
            "is_exceeded": is_exceeded,
            "over_amount": float(over_amt),
        })
        budget_list.append(item)

    overall_percentage = round(float(total_spent_in_budgets / total_budgeted * 100), 1) if total_budgeted > 0 else 0.0

    return {
        "month": target_month,
        "year": target_year,
        "summary": {
            "total_budgeted": float(total_budgeted),
            "total_spent": float(total_spent_in_budgets),
            "total_remaining": float(max(Decimal("0.00"), total_budgeted - total_spent_in_budgets)),
            "overall_percentage_used": overall_percentage,
            "is_overall_exceeded": total_spent_in_budgets > total_budgeted,
        },
        "budgets": budget_list,
    }, 200


def set_or_update_budget(user_id: str, category_id: str, amount, month: int = None, year: int = None):
    target_month, target_year, err = _validate_period(month, year)
    if err:
        return {"error": err}, 400

    amount_dec, err = parse_decimal_amount(amount, "Budget amount")
    if err:
        return {"error": err}, 400

    if not isinstance(category_id, str) or not category_id.strip():
        return {"error": "Invalid category selected for this user."}, 400

    category = db.session.get(Category, category_id.strip())
    if not category or category.user_id != user_id:
        return {"error": "Invalid category selected for this user."}, 400
    if category.type != "expense":
        return {"error": "Budgets can only be set for expense categories."}, 400

    budget = Budget.query.filter_by(
        user_id=user_id,
        category_id=category.id,
        month=target_month,
        year=target_year,
    ).first()

    if budget:
        budget.amount = amount_dec
    else:
        budget = Budget(
            user_id=user_id,
            category_id=category.id,
            amount=amount_dec,
            month=target_month,
            year=target_year,
        )
        db.session.add(budget)

    db.session.commit()
    return {"budget": budget.to_dict()}, 200


def delete_budget(user_id: str, budget_id: str):
    budget = db.session.get(Budget, budget_id)
    if not budget or budget.user_id != user_id:
        return {"error": "Budget not found."}, 404

    db.session.delete(budget)
    db.session.commit()
    return {"message": "Budget deleted successfully."}, 200
