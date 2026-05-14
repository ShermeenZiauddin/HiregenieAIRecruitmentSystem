"""
app/routes/superadmin.py
Routes for the platform super-admin panel.
Protected by a separate 'superadmin' role stored in session.
"""
import os
from functools import wraps

from flask import (
    Blueprint, jsonify, redirect, render_template,
    request, session, url_for
)
from werkzeug.security import check_password_hash

from app.services.superadmin_service import (
    delete_company,
    get_all_companies,
    get_company_detail,
    get_platform_stats,
    update_company_info,
)

superadmin_bp = Blueprint("superadmin", __name__, url_prefix="/superadmin")


# ── Guard decorator ───────────────────────────────────────────────────────────

def superadmin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if session.get("superadmin") is not True:
            if request.path.startswith("/superadmin/api/"):
                return jsonify({"error": "Unauthorized"}), 401
            return redirect(url_for("superadmin.login"))
        return f(*args, **kwargs)
    return wrapper


# ── Auth ──────────────────────────────────────────────────────────────────────

@superadmin_bp.route("/login", methods=["GET", "POST"])
def login():
    if session.get("superadmin"):
        return redirect(url_for("superadmin.dashboard"))

    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        sa_user = os.getenv("SUPERADMIN_USERNAME", "superadmin")
        sa_hash = os.getenv("SUPERADMIN_PASSWORD_HASH", "")

        # Fall back to plain-text env var for easy local dev
        sa_plain = os.getenv("SUPERADMIN_PASSWORD", "")

        authed = (
            username == sa_user and (
                (sa_hash and check_password_hash(sa_hash, password)) or
                (sa_plain and password == sa_plain)
            )
        )
        if authed:
            session["superadmin"] = True
            session["superadmin_name"] = username
            return redirect(url_for("superadmin.dashboard"))
        error = "Invalid credentials."

    return render_template("superadmin/login.html", error=error)


@superadmin_bp.route("/logout")
def logout():
    session.pop("superadmin", None)
    session.pop("superadmin_name", None)
    return redirect(url_for("superadmin.login"))


# ── Pages ─────────────────────────────────────────────────────────────────────

@superadmin_bp.route("/")
@superadmin_required
def dashboard():
    return render_template("superadmin/dashboard.html")


@superadmin_bp.route("/companies")
@superadmin_required
def companies():
    return render_template("superadmin/companies.html")


# ── API ───────────────────────────────────────────────────────────────────────

@superadmin_bp.route("/api/stats")
@superadmin_required
def api_stats():
    try:
        return jsonify(get_platform_stats())
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@superadmin_bp.route("/api/companies")
@superadmin_required
def api_companies():
    try:
        return jsonify({"companies": get_all_companies()})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@superadmin_bp.route("/api/companies/<int:company_id>")
@superadmin_required
def api_company_detail(company_id):
    try:
        data = get_company_detail(company_id)
        if not data:
            return jsonify({"error": "Company not found"}), 404
        return jsonify(data)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@superadmin_bp.route("/api/companies/<int:company_id>", methods=["PATCH"])
@superadmin_required
def api_update_company(company_id):
    body = request.get_json(silent=True) or {}
    name     = (body.get("name") or "").strip()
    industry = (body.get("industry") or "").strip()
    website  = (body.get("website") or "").strip()
    if not name:
        return jsonify({"error": "Company name is required."}), 400
    try:
        update_company_info(company_id, name, industry, website)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@superadmin_bp.route("/api/companies/<int:company_id>", methods=["DELETE"])
@superadmin_required
def api_delete_company(company_id):
    try:
        delete_company(company_id)
        return jsonify({"ok": True})
    except Exception as e:
        return jsonify({"error": str(e)}), 500