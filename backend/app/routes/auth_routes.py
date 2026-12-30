from flask import Blueprint, request
from app.services.auth_service import (
    register_user,
    login_user,
    logout_user,
    get_user_profile,
    update_user_profile,
    request_password_reset,
    reset_password_with_token,
)
from app.utils.auth_decorator import token_required
from app.utils.error_handlers import success_response, error_response
from app.utils.rate_limiter import rate_limit

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")


def _json_dict():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@auth_bp.route("/register", methods=["POST"])
@rate_limit(max_requests=10, window_seconds=60)
def register():
    data = _json_dict()
    result, status_code = register_user(
        data.get("name"),
        data.get("email"),
        data.get("password"),
        data.get("currency", "INR"),
    )
    if status_code != 201:
        return error_response(result.get("error", "Registration failed"), code="REGISTRATION_ERROR", status_code=status_code)

    return success_response(data=result, message="Registration successful", status_code=201)


@auth_bp.route("/login", methods=["POST"])
@rate_limit(max_requests=10, window_seconds=60)
def login():
    data = _json_dict()
    result, status_code = login_user(data.get("email"), data.get("password"))
    if status_code != 200:
        return error_response(result.get("error", "Login failed"), code="AUTH_ERROR", status_code=status_code)

    return success_response(data=result, message="Login successful", status_code=200)


@auth_bp.route("/logout", methods=["POST"])
@token_required
def logout(current_user_id):
    result, status_code = logout_user(current_user_id)
    if status_code != 200:
        return error_response(result.get("error", "Logout failed"), code="AUTH_ERROR", status_code=status_code)
    return success_response(data=result, message="Logged out successfully")


@auth_bp.route("/me", methods=["GET"])
@token_required
def get_me(current_user_id):
    result, status_code = get_user_profile(current_user_id)
    if status_code != 200:
        return error_response(result.get("error", "User not found"), code="NOT_FOUND", status_code=status_code)

    return success_response(data=result, message="User profile retrieved")


@auth_bp.route("/profile", methods=["PUT"])
@token_required
def update_profile(current_user_id):
    data = _json_dict()
    result, status_code = update_user_profile(
        current_user_id,
        name=data.get("name"),
        email=data.get("email"),
        currency=data.get("currency"),
        new_password=data.get("new_password"),
        current_password=data.get("current_password"),
    )
    if status_code != 200:
        return error_response(result.get("error", "Update profile failed"), code="UPDATE_ERROR", status_code=status_code)

    return success_response(data=result, message="Profile updated successfully")


@auth_bp.route("/forgot-password", methods=["POST"])
@rate_limit(max_requests=5, window_seconds=60)
def forgot_password():
    data = _json_dict()
    result, status_code = request_password_reset(data.get("email"))
    if status_code != 200:
        return error_response(result.get("error", "Password reset request failed"), code="RESET_ERROR", status_code=status_code)

    return success_response(data=result, message=result.get("message", "Reset instructions sent"))


@auth_bp.route("/reset-password", methods=["POST"])
@rate_limit(max_requests=5, window_seconds=60)
def reset_user_password():
    data = _json_dict()
    result, status_code = reset_password_with_token(data.get("token"), data.get("new_password"))
    if status_code != 200:
        return error_response(result.get("error", "Password reset failed"), code="RESET_ERROR", status_code=status_code)

    return success_response(data=result, message=result.get("message", "Password reset successfully"))
