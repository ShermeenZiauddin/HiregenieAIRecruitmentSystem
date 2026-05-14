import uuid
from functools import wraps
from flask import session, redirect, url_for, jsonify, request


def generate_thread_id() -> str:
    return str(uuid.uuid4())


def init_session():
    if "thread_id" not in session:
        session["thread_id"] = generate_thread_id()


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))

        if session.get("role") != "admin":
            # Return JSON for API routes, redirect for page routes
            if request.path.startswith("/api/"):
                return jsonify({"error": "Admin access required."}), 403
            return redirect(url_for("views.dashboard"))

        return f(*args, **kwargs)
    return wrapper