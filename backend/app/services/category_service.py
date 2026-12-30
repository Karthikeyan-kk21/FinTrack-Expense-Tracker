from app.extensions import db
from app.models.category import Category
from app.models.transaction import Transaction
from app.models.budget import Budget
from app.utils.validators import clean_str, validate_hex_color


def get_categories(user_id: str, category_type: str = None):
    query = Category.query.filter_by(user_id=user_id)
    if category_type and category_type in ("income", "expense"):
        query = query.filter_by(type=category_type)

    categories = query.order_by(Category.is_default.desc(), Category.name.asc()).all()
    return [c.to_dict() for c in categories], 200


def create_category(user_id: str, name: str, category_type: str, icon: str = "Tag", color: str = "#6366F1"):
    name_cleaned, err = clean_str(name, "Category name", required=True, max_len=50)
    if err:
        return {"error": err}, 400

    type_cleaned, err = clean_str(category_type, "Category type", required=True, max_len=10)
    if err:
        return {"error": err}, 400
    type_cleaned = type_cleaned.lower()
    if type_cleaned not in ("income", "expense"):
        return {"error": "Category type must be either 'income' or 'expense'."}, 400

    icon_cleaned, err = clean_str(icon or "Tag", "Icon", required=True, max_len=50)
    if err:
        return {"error": err}, 400

    color_cleaned, err = validate_hex_color(color, default="#6366F1")
    if err:
        return {"error": err}, 400

    existing = Category.query.filter_by(user_id=user_id, name=name_cleaned, type=type_cleaned).first()
    if existing:
        return {"error": f"A {type_cleaned} category named '{name_cleaned}' already exists."}, 409

    category = Category(
        user_id=user_id,
        name=name_cleaned,
        type=type_cleaned,
        icon=icon_cleaned,
        color=color_cleaned,
        is_default=False,
    )
    db.session.add(category)
    db.session.commit()

    return {"category": category.to_dict()}, 201


def update_category(user_id: str, category_id: str, name: str = None, icon: str = None, color: str = None):
    category = db.session.get(Category, category_id)
    if not category or category.user_id != user_id:
        return {"error": "Category not found."}, 404

    if name is not None:
        name_cleaned, err = clean_str(name, "Category name", required=True, max_len=50)
        if err:
            return {"error": err}, 400
        if name_cleaned != category.name:
            existing = Category.query.filter_by(user_id=user_id, name=name_cleaned, type=category.type).first()
            if existing:
                return {"error": f"A {category.type} category named '{name_cleaned}' already exists."}, 409
            category.name = name_cleaned

    if icon is not None:
        icon_cleaned, err = clean_str(icon, "Icon", required=True, max_len=50)
        if err:
            return {"error": err}, 400
        category.icon = icon_cleaned

    if color is not None:
        color_cleaned, err = validate_hex_color(color)
        if err:
            return {"error": err}, 400
        category.color = color_cleaned

    db.session.commit()
    return {"category": category.to_dict()}, 200


def delete_category(user_id: str, category_id: str):
    category = db.session.get(Category, category_id)
    if not category or category.user_id != user_id:
        return {"error": "Category not found."}, 404

    transaction_count = Transaction.query.filter_by(user_id=user_id, category_id=category_id).count()
    if transaction_count > 0:
        return {
            "error": f"Cannot delete category '{category.name}' because it is linked to {transaction_count} transaction(s). Please reassign or delete the transactions first."
        }, 400

    Budget.query.filter_by(user_id=user_id, category_id=category_id).delete()

    db.session.delete(category)
    db.session.commit()
    return {"message": f"Category '{category.name}' deleted successfully."}, 200
