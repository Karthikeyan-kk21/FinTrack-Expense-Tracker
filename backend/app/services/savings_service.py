from datetime import date
from decimal import Decimal
from app.extensions import db
from app.models.savings import SavingsGoal, SavingsDeposit
from app.utils.validators import clean_str, parse_decimal_amount, validate_hex_color, parse_iso_date


def get_savings_goals(user_id: str):
    goals = SavingsGoal.query.filter_by(user_id=user_id).order_by(SavingsGoal.created_at.desc()).all()

    total_target = sum((Decimal(str(g.target_amount)) for g in goals), Decimal("0.00"))
    total_saved = sum((Decimal(str(g.current_amount)) for g in goals), Decimal("0.00"))
    overall_percentage = round(float(total_saved / total_target * 100), 1) if total_target > 0 else 0.0

    return {
        "summary": {
            "total_goals": len(goals),
            "total_target": float(total_target),
            "total_saved": float(total_saved),
            "total_remaining": float(max(Decimal("0.00"), total_target - total_saved)),
            "overall_percentage": min(100.0, overall_percentage),
            "completed_goals": sum(1 for g in goals if Decimal(str(g.current_amount)) >= Decimal(str(g.target_amount))),
        },
        "goals": [g.to_dict() for g in goals],
    }, 200


def create_savings_goal(
    user_id: str,
    title: str,
    target_amount,
    initial_amount=0.0,
    target_date: str = None,
    color: str = "#10B981",
    icon: str = "PiggyBank",
):
    title_cleaned, err = clean_str(title, "Goal title", required=True, max_len=120)
    if err:
        return {"error": err}, 400

    target_dec, err = parse_decimal_amount(target_amount, "Target amount")
    if err:
        return {"error": err}, 400

    if initial_amount is None or initial_amount == "":
        initial_dec = Decimal("0.00")
    else:
        initial_dec, err = parse_decimal_amount(initial_amount, "Initial deposit", allow_zero=True)
        if err:
            return {"error": err}, 400

    t_date, err = parse_iso_date(target_date, "target date")
    if err:
        return {"error": err}, 400

    color_cleaned, err = validate_hex_color(color, default="#10B981")
    if err:
        return {"error": err}, 400

    icon_cleaned, err = clean_str(icon or "PiggyBank", "Icon", required=True, max_len=50)
    if err:
        return {"error": err}, 400

    goal = SavingsGoal(
        user_id=user_id,
        title=title_cleaned,
        target_amount=target_dec,
        current_amount=initial_dec,
        target_date=t_date,
        color=color_cleaned,
        icon=icon_cleaned,
    )
    db.session.add(goal)
    db.session.flush()

    if initial_dec > 0:
        deposit = SavingsDeposit(
            user_id=user_id,
            goal_id=goal.id,
            amount=initial_dec,
            note="Initial deposit",
            deposit_date=date.today(),
        )
        db.session.add(deposit)

    db.session.commit()
    return {"goal": goal.to_dict()}, 201


def update_savings_goal(
    user_id: str,
    goal_id: str,
    title: str = None,
    target_amount=None,
    target_date: str = None,
    color: str = None,
    icon: str = None,
):
    goal = db.session.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user_id:
        return {"error": "Savings goal not found."}, 404

    if title is not None:
        title_cleaned, err = clean_str(title, "Title", required=True, max_len=120)
        if err:
            return {"error": err}, 400
        goal.title = title_cleaned

    if target_amount is not None:
        target_dec, err = parse_decimal_amount(target_amount, "Target amount")
        if err:
            return {"error": err}, 400
        goal.target_amount = target_dec

    if target_date is not None:
        t_date, err = parse_iso_date(target_date, "target date")
        if err:
            return {"error": err}, 400
        goal.target_date = t_date

    if color is not None:
        color_cleaned, err = validate_hex_color(color)
        if err:
            return {"error": err}, 400
        goal.color = color_cleaned

    if icon is not None:
        icon_cleaned, err = clean_str(icon, "Icon", required=True, max_len=50)
        if err:
            return {"error": err}, 400
        goal.icon = icon_cleaned

    db.session.commit()
    return {"goal": goal.to_dict()}, 200


def delete_savings_goal(user_id: str, goal_id: str):
    goal = db.session.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user_id:
        return {"error": "Savings goal not found."}, 404

    db.session.delete(goal)
    db.session.commit()
    return {"message": "Savings goal deleted successfully."}, 200


def add_savings_deposit(user_id: str, goal_id: str, amount, note: str = None, deposit_date: str = None):
    goal = db.session.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user_id:
        return {"error": "Savings goal not found."}, 404

    amt_dec, err = parse_decimal_amount(amount, "Deposit amount")
    if err:
        return {"error": err}, 400

    note_cleaned, err = clean_str(note, "Note", max_len=255)
    if err:
        return {"error": err}, 400

    if deposit_date:
        d_date, err = parse_iso_date(deposit_date, "deposit date")
        if err:
            return {"error": err}, 400
    else:
        d_date = date.today()

    deposit = SavingsDeposit(
        user_id=user_id,
        goal_id=goal_id,
        amount=amt_dec,
        note=note_cleaned or None,
        deposit_date=d_date,
    )
    db.session.add(deposit)

    # Atomic SQL increment to prevent lost updates and float drift
    SavingsGoal.query.filter_by(id=goal_id, user_id=user_id).update(
        {SavingsGoal.current_amount: SavingsGoal.current_amount + amt_dec}
    )
    db.session.commit()
    db.session.refresh(goal)

    return {
        "deposit": deposit.to_dict(),
        "goal": goal.to_dict(),
    }, 201


def get_savings_deposits(user_id: str, goal_id: str):
    goal = db.session.get(SavingsGoal, goal_id)
    if not goal or goal.user_id != user_id:
        return {"error": "Savings goal not found."}, 404

    deposits = SavingsDeposit.query.filter_by(goal_id=goal_id, user_id=user_id).order_by(
        SavingsDeposit.deposit_date.desc(),
        SavingsDeposit.created_at.desc(),
    ).all()
    return {"deposits": [d.to_dict() for d in deposits]}, 200
