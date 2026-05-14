import re
from flask import (
    Blueprint, jsonify, redirect,
    render_template, request, session, url_for
)

from app.services.auth_service import login_required, admin_required
from app.services.user_service import (
    get_user_by_email, get_user_by_id,
    verify_password, create_user, update_password,
    create_company,
    create_reset_token, get_valid_reset_token, mark_token_used,
    create_invitation, get_company_members, remove_member,
    update_member_role,
)
from app.services.email_service import send_reset_email, send_invite_email

auth_bp = Blueprint("auth", __name__)


def _validate_password(pw: str) -> str | None:
    if len(pw) < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[0-9]", pw):
        return "Password must contain at least one number."
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>_\-\+=/\\]", pw):
        return "Password must contain at least one special character."
    return None


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))

    if request.method == "POST":
        email    = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            return render_template("login.html", error="Email and password are required.")

        try:
            user = get_user_by_email(email)
            if not user or not verify_password(password, user["password"]):
                return render_template("login.html", error="Invalid email or password.")

            # ← role stored in session here
            session["user_id"]      = user["id"]
            session["user"]         = user["email"]
            session["name"]         = user["name"]
            session["role"]         = user["role"]
            session["company_id"]   = user["company_id"]
            session["company_name"] = user["company_name"]

            return redirect(url_for("views.dashboard"))

        except Exception as e:
            print("Login error:", e)
            return render_template("login.html", error="Something went wrong. Please try again.")

    return render_template("login.html")



@auth_bp.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("auth.login"))



@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))

    if request.method == "POST":
        name             = request.form.get("name", "").strip()
        email            = request.form.get("email", "").strip().lower()
        pw               = request.form.get("password", "")
        confirm          = request.form.get("confirm_password", "")
        company_name     = request.form.get("company_name", "").strip()
        company_industry = request.form.get("company_industry", "").strip() or None
        company_website  = request.form.get("company_website", "").strip() or None

        ctx = {
            "name": name, "email": email, "company_name": company_name,
            "company_industry": company_industry, "company_website": company_website,
        }

        if not all([name, email, pw, confirm, company_name]):
            return render_template("register.html",
                                   error="All required fields must be filled.", **ctx)

        # Company name: minimum 2 characters
        if len(company_name) < 2:
            return render_template("register.html",
                                   error="Company name must be at least 2 characters.", **ctx)

        # Full name: min 2 chars, not numbers only
        if len(name) < 2:
            return render_template("register.html",
                                   error="Full name must be at least 2 characters.", **ctx)
        if re.match(r"^[0-9]+$", name):
            return render_template("register.html",
                                   error="Full name cannot be numbers only.", **ctx)

        # Strict email: must be local@domain.tld with TLD >= 2 letters
        if not re.match(r"^[^\s@]+@[^\s@]+\.[a-zA-Z]{2,}$", email):
            return render_template("register.html",
                                   error="Please enter a valid email address (e.g. you@company.com).", **ctx)

        pw_error = _validate_password(pw)
        if pw_error:
            return render_template("register.html", error=pw_error, **ctx)

        if pw != confirm:
            return render_template("register.html", error="Passwords do not match.", **ctx)

        try:
            if get_user_by_email(email):
                return render_template("register.html",
                                       error="An account with this email already exists.", **ctx)

            company = create_company(name=company_name, industry=company_industry,
                                     website=company_website)
            # Self-registering user is always admin
            user = create_user(email=email, password=pw, name=name,
                               company_id=company["id"], role="admin")

            session["user_id"]        = user["id"]
            session["user"]           = user["email"]
            session["name"]           = user["name"]
            session["role"]           = user["role"]
            session["company_id"]     = company["id"]
            session["company_name"]   = company["name"]
            session["fresh_register"] = True   # flag for onboarding wizard

            return redirect(url_for("views.setup_knowledge"))

        except Exception as e:
            print("Register error:", e)
            return render_template("register.html",
                                   error="Registration failed. Please try again.", **ctx)

    return render_template("register.html")



@auth_bp.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if not email:
            return render_template("forgot_password.html",
                                   error="Please enter your email address.")
        if not re.match(r"^[^\s@]+@[^\s@]+\.[a-zA-Z]{2,}$", email):
            return render_template("forgot_password.html",
                                   error="Please enter a valid email address (e.g. you@company.com).")
        try:
            user = get_user_by_email(email)
            if user:
                token     = create_reset_token(user["id"])
                reset_url = url_for("auth.reset_password", token=token, _external=True)
                send_reset_email(to_email=user["email"], to_name=user["name"],
                                 reset_url=reset_url)

            return render_template(
                "forgot_password.html",
                success="If that email is registered, a reset link has been sent."
            )
        except Exception as e:
            print("Forgot password error:", e)
            return render_template("forgot_password.html",
                                   error="Failed to send reset email. Please try again.")

    return render_template("forgot_password.html")



@auth_bp.route("/reset-password/<token>", methods=["GET", "POST"])
def reset_password(token):
    if "user_id" in session:
        return redirect(url_for("views.dashboard"))

    token_data = get_valid_reset_token(token)
    if not token_data:
        return render_template("reset_password.html",
                               error="This reset link is invalid or has expired.",
                               token_invalid=True)

    if request.method == "POST":
        pw      = request.form.get("password", "")
        confirm = request.form.get("confirm_password", "")

        if not pw or not confirm:
            return render_template("reset_password.html",
                                   error="Both fields are required.", token=token)

        pw_error = _validate_password(pw)
        if pw_error:
            return render_template("reset_password.html", error=pw_error, token=token)

        if pw != confirm:
            return render_template("reset_password.html",
                                   error="Passwords do not match.", token=token)

        try:
            update_password(token_data["user_id"], pw)
            mark_token_used(token)
            return render_template("reset_password.html", success=True)
        except Exception as e:
            print("Reset password error:", e)
            return render_template("reset_password.html",
                                   error="Failed to reset password. Please try again.",
                                   token=token)

    return render_template("reset_password.html", token=token)



@auth_bp.route("/api/change-password", methods=["POST"])
@login_required
def change_password():
    try:
        data       = request.get_json()
        current_pw = data.get("current_password", "")
        new_pw     = data.get("new_password", "")
        confirm_pw = data.get("confirm_password", "")

        if not all([current_pw, new_pw, confirm_pw]):
            return jsonify({"error": "All fields are required."}), 400

        pw_error = _validate_password(new_pw)
        if pw_error:
            return jsonify({"error": pw_error}), 400

        if new_pw != confirm_pw:
            return jsonify({"error": "New passwords do not match."}), 400

        if current_pw == new_pw:
            return jsonify({"error": "New password must differ from the current one."}), 400

        user = get_user_by_email(get_user_by_id(session["user_id"])["email"])
        if not verify_password(current_pw, user["password"]):
            return jsonify({"error": "Current password is incorrect."}), 401

        update_password(session["user_id"], new_pw)
        return jsonify({"message": "Password updated successfully."})

    except Exception as e:
        print("Change password error:", e)
        return jsonify({"error": "Failed to update password. Please try again."}), 500

#send invite to member
@auth_bp.route("/api/invite-member", methods=["POST"])
@admin_required
def invite_member():
    try:
        data  = request.get_json()
        email = data.get("email", "").strip().lower()
        name  = data.get("name", "").strip()
        role  = data.get("role", "member")  # "admin" or "member"

        if not email or not name:
            return jsonify({"error": "Name and email are required."}), 400

        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
            return jsonify({"error": "Please enter a valid email address."}), 400

        if role not in ("admin", "member"):
            role = "member"

        if get_user_by_email(email):
            return jsonify({"error": "A user with this email already exists."}), 409

        invite = create_invitation(
            company_id=session["company_id"],
            invited_by=session["user_id"],
            email=email,
            name=name,
            role=role,
        )

        login_url = url_for("auth.login", _external=True)
        send_invite_email(
            to_email=email,
            to_name=name,
            invited_by_name=session["name"],
            company_name=session["company_name"],
            temp_password=invite["temp_password"],
            login_url=login_url,
        )

        return jsonify({
            "message": f"Invitation sent to {email}.",
            "member": {
                "id":    invite["user_id"],
                "name":  name,
                "email": email,
                "role":  invite["role"],
            }
        })

    except Exception as e:
        print("Invite member error:", e)
        return jsonify({"error": "Failed to send invitation. Please try again."}), 500



@auth_bp.route("/api/team-members", methods=["GET"])
@admin_required
def team_members():
    try:
        members = get_company_members(session["company_id"])
        # Exclude self — frontend shows current user separately
        members = [m for m in members if m["id"] != session["user_id"]]
        return jsonify({"members": members})
    except Exception as e:
        print("Team members error:", e)
        return jsonify({"error": "Failed to load team members."}), 500


@auth_bp.route("/api/update-member-role/<int:user_id>", methods=["PATCH"])
@admin_required
def update_role(user_id):
    try:
        if user_id == session["user_id"]:
            return jsonify({"error": "You cannot change your own role."}), 400

        data     = request.get_json()
        new_role = data.get("role", "")

        if new_role not in ("admin", "member"):
            return jsonify({"error": "Role must be 'admin' or 'member'."}), 400

        update_member_role(
            user_id=user_id,
            company_id=session["company_id"],
            new_role=new_role,
        )
        return jsonify({"message": f"Role updated to {new_role}."})

    except Exception as e:
        print("Update role error:", e)
        return jsonify({"error": "Failed to update role. Please try again."}), 500


@auth_bp.route("/api/remove-member/<int:user_id>", methods=["DELETE"])
@admin_required
def remove_team_member(user_id):
    try:
        if user_id == session["user_id"]:
            return jsonify({"error": "You cannot remove yourself."}), 400

        remove_member(user_id=user_id, company_id=session["company_id"])
        return jsonify({"message": "Member removed."})

    except Exception as e:
        print("Remove member error:", e)
        return jsonify({"error": "Failed to remove member. Please try again."}), 500