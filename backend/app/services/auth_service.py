import re
from flask import current_app
from app.extensions import db
from app.models.user import User
from app.models.category import Category
from app.utils.constants import DEFAULT_EXPENSE_CATEGORIES, DEFAULT_INCOME_CATEGORIES, SUPPORTED_CURRENCIES
from app.utils.auth_decorator import generate_token, generate_password_reset_token, decode_token
from app.utils.validators import clean_str

EMAIL_REGEX = re.compile(r"^[\w\.-]+@[\w\.-]+\.\w+$")


def seed_default_categories(user_id: str):
    """Seed default income and expense categories for a newly registered user."""
    categories_to_add = []

    for item in DEFAULT_EXPENSE_CATEGORIES:
        categories_to_add.append(Category(
            user_id=user_id,
            name=item["name"],
            type="expense",
            icon=item["icon"],
            color=item["color"],
            is_default=True,
        ))

    for item in DEFAULT_INCOME_CATEGORIES:
        categories_to_add.append(Category(
            user_id=user_id,
            name=item["name"],
            type="income",
            icon=item["icon"],
            color=item["color"],
            is_default=True,
        ))

    db.session.add_all(categories_to_add)


def register_user(name, email, password, currency="INR"):
    name, err = clean_str(name, "Name", required=True, min_len=2, max_len=100)
    if err:
        return {"error": err}, 400

    email, err = clean_str(email, "Email", required=True, max_len=255)
    if err:
        return {"error": err}, 400
    email = email.lower()
    if not EMAIL_REGEX.match(email):
        return {"error": "Invalid email address."}, 400

    if not isinstance(password, str) or len(password) < 6 or len(password) > 128:
        return {"error": "Password must be between 6 and 128 characters long."}, 400

    currency, err = clean_str(currency or "INR", "Currency", required=True, max_len=10)
    if err:
        return {"error": err}, 400
    currency = currency.upper()
    if currency not in SUPPORTED_CURRENCIES:
        return {"error": f"Unsupported currency '{currency}'."}, 400

    if User.query.filter_by(email=email).first():
        return {"error": "An account with this email already exists."}, 409

    user = User(name=name, email=email, currency=currency)
    user.set_password(password)

    db.session.add(user)
    db.session.flush()
    seed_default_categories(user.id)
    db.session.commit()

    token = generate_token(user.id, token_version=user.token_version)
    return {"user": user.to_dict(), "token": token}, 201


def login_user(email, password):
    email, err = clean_str(email, "Email", required=True, max_len=255)
    if err or not isinstance(password, str) or not password:
        return {"error": "Email and password are required."}, 400

    email = email.lower()
    user = User.query.filter_by(email=email).first()
    if not user or not user.check_password(password):
        return {"error": "Invalid email or password."}, 401

    token = generate_token(user.id, token_version=user.token_version)
    return {"user": user.to_dict(), "token": token}, 200


def logout_user(user_id: str):
    user = db.session.get(User, user_id)
    if not user:
        return {"error": "User not found."}, 404
    user.token_version += 1
    db.session.commit()
    return {"message": "Logged out successfully."}, 200


def get_user_profile(user_id: str):
    user = db.session.get(User, user_id)
    if not user:
        return {"error": "User not found."}, 404
    return {"user": user.to_dict()}, 200


def update_user_profile(user_id: str, name=None, email=None, currency=None, new_password=None, current_password=None):
    user = db.session.get(User, user_id)
    if not user:
        return {"error": "User not found."}, 404

    if name is not None:
        cleaned_name, err = clean_str(name, "Name", required=True, min_len=2, max_len=100)
        if err:
            return {"error": err}, 400
        user.name = cleaned_name

    if email is not None:
        cleaned_email, err = clean_str(email, "Email", required=True, max_len=255)
        if err:
            return {"error": err}, 400
        cleaned_email = cleaned_email.lower()
        if not EMAIL_REGEX.match(cleaned_email):
            return {"error": "Invalid email address format."}, 400
        if cleaned_email != user.email:
            existing = User.query.filter_by(email=cleaned_email).first()
            if existing and existing.id != user.id:
                return {"error": "This email address is already in use by another account."}, 409
            user.email = cleaned_email

    if currency is not None:
        cleaned_currency, err = clean_str(currency, "Currency", required=True, max_len=10)
        if err:
            return {"error": err}, 400
        cleaned_currency = cleaned_currency.upper()
        if cleaned_currency not in SUPPORTED_CURRENCIES:
            return {"error": f"Unsupported currency '{cleaned_currency}'."}, 400
        user.currency = cleaned_currency

    password_changed = False
    if new_password is not None and new_password != "":
        if not isinstance(current_password, str) or not current_password or not user.check_password(current_password):
            return {"error": "Current password is incorrect."}, 400
        if not isinstance(new_password, str) or len(new_password) < 6 or len(new_password) > 128:
            return {"error": "New password must be between 6 and 128 characters long."}, 400
        user.set_password(new_password)
        user.token_version += 1
        password_changed = True

    db.session.commit()
    result = {"user": user.to_dict()}
    if password_changed:
        result["token"] = generate_token(user.id, token_version=user.token_version)
    return result, 200


def request_password_reset(email):
    email, err = clean_str(email, "Email", required=True, max_len=255)
    if err:
        return {"error": err}, 400
    email = email.lower()
    if not EMAIL_REGEX.match(email):
        return {"error": "A valid email address is required."}, 400

    user = User.query.filter_by(email=email).first()
    if user:
        reset_token = generate_password_reset_token(user.id, user.token_version)
        # In production, send reset_token via email service; log in dev for local testing
        if current_app.debug or current_app.config.get("FLASK_ENV") != "production":
            current_app.logger.info(f"[DEV] Password reset token for {email}: {reset_token}")

    # Always return a generic response to prevent email enumeration
    return {
        "message": "If an account exists for that email, password reset instructions have been issued."
    }, 200


def reset_password_with_token(token, new_password):
    if not isinstance(token, str) or not token.strip():
        return {"error": "Password reset token is required."}, 400

    if not isinstance(new_password, str) or len(new_password) < 6 or len(new_password) > 128:
        return {"error": "New password must be between 6 and 128 characters long."}, 400

    payload = decode_token(token.strip(), expected_purpose="password_reset")
    if "error" in payload:
        return {"error": "Reset token is invalid or has expired."}, 400

    user = db.session.get(User, payload.get("sub"))
    if not user or payload.get("tv") != user.token_version:
        return {"error": "Reset token is invalid or has already been used."}, 400

    user.set_password(new_password)
    user.token_version += 1
    db.session.commit()

    return {"message": "Password has been successfully updated."}, 200
