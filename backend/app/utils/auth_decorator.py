import jwt
from datetime import datetime, timedelta, timezone
from functools import wraps
from flask import request, current_app
from app.extensions import db
from app.models.user import User
from app.utils.error_handlers import error_response


def generate_token(user_id, token_version: int = 1):
    """Generate an access JWT token for a given user UUID string."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "purpose": "access",
        "iat": now,
        "exp": now + current_app.config["JWT_ACCESS_TOKEN_EXPIRES"],
    }
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def generate_password_reset_token(user_id, token_version: int) -> str:
    """Generate a short-lived (15 min) single-use password reset JWT."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "tv": token_version,
        "purpose": "password_reset",
        "iat": now,
        "exp": now + timedelta(minutes=15),
    }
    return jwt.encode(payload, current_app.config["JWT_SECRET_KEY"], algorithm="HS256")


def decode_token(token, expected_purpose: str = "access"):
    """Decode and validate a JWT token for the expected purpose."""
    try:
        payload = jwt.decode(
            token,
            current_app.config["JWT_SECRET_KEY"],
            algorithms=["HS256"],
        )
        if payload.get("purpose", "access") != expected_purpose:
            return {"error": "TOKEN_INVALID", "message": "Authentication token is invalid"}
        return payload
    except jwt.ExpiredSignatureError:
        return {"error": "TOKEN_EXPIRED", "message": "Authentication token has expired"}
    except jwt.InvalidTokenError:
        return {"error": "TOKEN_INVALID", "message": "Authentication token is invalid"}


def token_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        token = None

        auth_header = request.headers.get("Authorization")
        if auth_header:
            parts = auth_header.split(" ")
            if len(parts) == 2 and parts[0].lower() == "bearer":
                token = parts[1]

        if not token and "access_token" in request.cookies:
            token = request.cookies.get("access_token")

        if not token:
            return error_response("Authentication token is missing.", code="UNAUTHORIZED", status_code=401)

        payload = decode_token(token, expected_purpose="access")
        if "error" in payload:
            return error_response(payload["message"], code=payload["error"], status_code=401)

        user_id = payload.get("sub")
        user = db.session.get(User, user_id)
        if not user or payload.get("tv") != user.token_version:
            return error_response("Session has been revoked. Please log in again.", code="TOKEN_REVOKED", status_code=401)

        return f(current_user_id=user.id, *args, **kwargs)

    return decorated
