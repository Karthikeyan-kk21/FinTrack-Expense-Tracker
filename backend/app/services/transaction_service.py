from datetime import date
from sqlalchemy import or_, desc, asc
from sqlalchemy.orm import joinedload
from app.extensions import db
from app.models.transaction import Transaction
from app.models.category import Category
from app.utils.validators import clean_str, parse_decimal_amount, parse_iso_date


def get_transactions(
    user_id: str,
    transaction_type: str = None,
    category_id: str = None,
    start_date: str = None,
    end_date: str = None,
    search: str = None,
    sort_by: str = "transaction_date",
    sort_order: str = "desc",
    page: int = 1,
    limit: int = 10,
):
    query = Transaction.query.filter_by(user_id=user_id)

    if transaction_type:
        t_type = transaction_type.strip().lower()
        if t_type not in ("income", "expense"):
            return {"error": "Transaction type filter must be 'income' or 'expense'."}, 400
        query = query.filter_by(type=t_type)

    if category_id:
        query = query.filter_by(category_id=category_id)

    if start_date:
        start_d, err = parse_iso_date(start_date, "start_date")
        if err:
            return {"error": err}, 400
        query = query.filter(Transaction.transaction_date >= start_d)

    if end_date:
        end_d, err = parse_iso_date(end_date, "end_date")
        if err:
            return {"error": err}, 400
        query = query.filter(Transaction.transaction_date <= end_d)

    if search:
        search_cleaned, err = clean_str(search, "Search", max_len=150)
        if err:
            return {"error": err}, 400
        if search_cleaned:
            search_pattern = f"%{search_cleaned}%"
            query = query.filter(
                or_(
                    Transaction.title.ilike(search_pattern),
                    Transaction.description.ilike(search_pattern),
                )
            )

    sort_column = Transaction.transaction_date
    if sort_by == "amount":
        sort_column = Transaction.amount
    elif sort_by == "title":
        sort_column = Transaction.title
    elif sort_by == "created_at":
        sort_column = Transaction.created_at

    if (sort_order or "").lower() == "asc":
        query = query.order_by(asc(sort_column), asc(Transaction.created_at))
    else:
        query = query.order_by(desc(sort_column), desc(Transaction.created_at))

    page = max(1, page or 1)
    limit = max(1, min(100, limit or 10))
    total_count = query.count()
    total_pages = max(1, (total_count + limit - 1) // limit)

    transactions = query.options(joinedload(Transaction.category)).offset((page - 1) * limit).limit(limit).all()

    return {
        "transactions": [t.to_dict() for t in transactions],
        "pagination": {
            "page": page,
            "limit": limit,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_prev": page > 1,
        },
    }, 200


def create_transaction(
    user_id: str,
    category_id: str,
    transaction_type: str,
    amount,
    title: str,
    description: str = None,
    transaction_date: str = None,
):
    title_cleaned, err = clean_str(title, "Transaction title", required=True, max_len=150)
    if err:
        return {"error": err}, 400

    t_type, err = clean_str(transaction_type, "Transaction type", required=True, max_len=10)
    if err:
        return {"error": err}, 400
    t_type = t_type.lower()
    if t_type not in ("income", "expense"):
        return {"error": "Transaction type must be 'income' or 'expense'."}, 400

    desc_cleaned, err = clean_str(description, "Description", max_len=2000)
    if err:
        return {"error": err}, 400

    amount_dec, err = parse_decimal_amount(amount, "Amount")
    if err:
        return {"error": err}, 400

    if not isinstance(category_id, str) or not category_id.strip():
        return {"error": "Invalid category selected for this user."}, 400

    category = db.session.get(Category, category_id.strip())
    if not category or category.user_id != user_id:
        return {"error": "Invalid category selected for this user."}, 400

    if category.type != t_type:
        return {"error": f"Category '{category.name}' is for '{category.type}', not '{t_type}'."}, 400

    if transaction_date:
        t_date, err = parse_iso_date(transaction_date, "transaction_date")
        if err:
            return {"error": err}, 400
    else:
        t_date = date.today()

    transaction = Transaction(
        user_id=user_id,
        category_id=category.id,
        type=t_type,
        amount=amount_dec,
        title=title_cleaned,
        description=desc_cleaned or None,
        transaction_date=t_date,
    )

    db.session.add(transaction)
    db.session.commit()

    return {"transaction": transaction.to_dict()}, 201


def get_transaction_by_id(user_id: str, transaction_id: str):
    transaction = db.session.get(Transaction, transaction_id)
    if not transaction or transaction.user_id != user_id:
        return {"error": "Transaction not found."}, 404
    return {"transaction": transaction.to_dict()}, 200


def update_transaction(user_id: str, transaction_id: str, data: dict):
    transaction = db.session.get(Transaction, transaction_id)
    if not transaction or transaction.user_id != user_id:
        return {"error": "Transaction not found."}, 404

    if "title" in data:
        title_cleaned, err = clean_str(data["title"], "Title", required=True, max_len=150)
        if err:
            return {"error": err}, 400
        transaction.title = title_cleaned

    if "amount" in data:
        amount_dec, err = parse_decimal_amount(data["amount"], "Amount")
        if err:
            return {"error": err}, 400
        transaction.amount = amount_dec

    new_type = transaction.type
    if "type" in data:
        t_type, err = clean_str(data["type"], "Type", required=True, max_len=10)
        if err:
            return {"error": err}, 400
        t_type = t_type.lower()
        if t_type not in ("income", "expense"):
            return {"error": "Type must be 'income' or 'expense'."}, 400
        new_type = t_type

    new_category_id = transaction.category_id
    if "category_id" in data:
        if not isinstance(data["category_id"], str) or not data["category_id"].strip():
            return {"error": "Invalid category selected for this user."}, 400
        new_category_id = data["category_id"].strip()

    # Always validate consistency between final category and final type
    category = db.session.get(Category, new_category_id)
    if not category or category.user_id != user_id:
        return {"error": "Invalid category selected for this user."}, 400
    if category.type != new_type:
        return {"error": f"Category '{category.name}' does not match transaction type '{new_type}'."}, 400

    transaction.type = new_type
    transaction.category_id = category.id

    if "description" in data:
        desc_cleaned, err = clean_str(data["description"], "Description", max_len=2000)
        if err:
            return {"error": err}, 400
        transaction.description = desc_cleaned or None

    if "transaction_date" in data:
        t_date, err = parse_iso_date(data["transaction_date"], "transaction_date")
        if err:
            return {"error": err}, 400
        if not t_date:
            return {"error": "Invalid date format. Expected YYYY-MM-DD."}, 400
        transaction.transaction_date = t_date

    db.session.commit()
    return {"transaction": transaction.to_dict()}, 200


def delete_transaction(user_id: str, transaction_id: str):
    transaction = db.session.get(Transaction, transaction_id)
    if not transaction or transaction.user_id != user_id:
        return {"error": "Transaction not found."}, 404

    db.session.delete(transaction)
    db.session.commit()
    return {"message": "Transaction deleted successfully."}, 200
