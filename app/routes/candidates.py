import json
import os
import re
import tempfile

from flask import (Blueprint, current_app, flash, jsonify,
                   redirect, render_template, request, session)
from werkzeug.utils import secure_filename

from app.extensions import mongo_collection
from app.services.auth_service import login_required
from app.services.db_service import fetch_jd_by_thread
from app.services.score_cache import save_scores, load_scores, invalidate_scores
from app.services.storage import (
    upload_resume, download_resume_to_disk,
    get_presigned_url, delete_resume,
)
from ai.resume_matcher import process_job_resumes

candidates_bp = Blueprint("candidates", __name__)


_CONTENT_TYPES = {
    "pdf":  "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument"
             ".wordprocessingml.document",
}


def _allowed_file(filename: str) -> bool:
    return (
        "." in filename and
        filename.rsplit(".", 1)[1].lower() in _CONTENT_TYPES
    )


def _content_type(filename: str) -> str:
    ext = filename.rsplit(".", 1)[1].lower()
    return _CONTENT_TYPES.get(ext, "application/octet-stream")


#Apply Form
@candidates_bp.route("/apply/<jd_id>", methods=["GET", "POST"])
def apply(jd_id):
    jd_row = _fetch_jd_with_company(jd_id)
    if not jd_row:
        return render_template("errors/404.html"), 404

    jd_data, company_id = jd_row

    # Check if application deadline has passed
    from datetime import date
    import json as _json
    _jd = jd_data if isinstance(jd_data, dict) else _json.loads(jd_data)
    deadline_str = _jd.get("deadline", "")
    is_expired = False
    if deadline_str:
        try:
            deadline_date = date.fromisoformat(deadline_str)
            is_expired = date.today() > deadline_date
        except ValueError:
            pass

    if is_expired:
        return render_template("apply_form.html", jd_id=jd_id,
                               expired=True, job_title=_jd.get("jobTitle", "this position"),
                               deadline=deadline_str)

    if request.method == "POST":
        name   = request.form.get("name",  "").strip()
        email  = request.form.get("email", "").strip()
        resume = request.files.get("resume")

        if not all([name, email, resume]):
            flash("All fields are required!", "error")
            return redirect(request.url)

        # Strict email validation: must match user@domain.tld (TLD ≥ 2 letters)
        import re
        if not re.match(r'^[^\s@]+@[^\s@]+\.[a-zA-Z]{2,}$', email):
            flash("Please enter a valid email address (e.g. john@example.com).", "error")
            return redirect(request.url)

        if len(name) < 2 or not re.search(r'[a-zA-Z]', name) or re.match(r'^[^a-zA-Z]+$', name):
            flash("Please enter a valid full name (must contain letters, not numbers only).", "error")
            return redirect(request.url)

        # Duplicate check: same email cannot apply to same JD twice
        existing = mongo_collection.find_one({"jd_id": jd_id, "company_id": company_id, "email": email.lower()})
        if existing:
            flash("You have already applied for this position.", "error")
            return redirect(request.url)

        if not _allowed_file(resume.filename):
            flash("Only PDF and DOCX resumes are allowed!", "error")
            return redirect(request.url)

        filename = secure_filename(f"{jd_id}_{name}_{resume.filename}")

        r2_key = upload_resume(
            file_obj=resume,
            filename=filename,
            company_id=company_id,
            content_type=_content_type(resume.filename),
        )

        mongo_collection.insert_one({
            "jd_id":       jd_id,
            "company_id":  company_id,
            "name":        name,
            "email":       email.lower(),
            "resume_file": filename,
            "scores":      None,
        })

        invalidate_scores(jd_id, company_id)

        # Fire notification to the company's HR admins
        try:
            from app.routes.notifications import create_notification
            job_title = _jd.get("jobTitle") or _jd.get("role") or "a position"
            create_notification(
                company_id=company_id,
                type_="new_application",
                title="New application received",
                message=f"{name} applied for {job_title}.",
            )
        except Exception as _ne:
            print("Notification error (apply):", _ne)

        flash("Application submitted successfully!", "success")
        return redirect(request.url)

    return render_template("apply_form.html", jd_id=jd_id, expired=False, job_title=_jd.get("jobTitle", "this position"))


@candidates_bp.route("/resumes/<int:company_id>/<filename>")
@login_required
def serve_resume(company_id, filename):
    """
    Redirect to a time-limited R2 presigned URL.
    The file is served directly from R2 — never passes through the server.
    Access is scoped: HR can only fetch resumes from their own company.
    """
    if session.get("company_id") != company_id:
        return jsonify({"error": "Access denied."}), 403

    from app.services.storage import _object_key
    key = _object_key(company_id, filename)

    try:
        url = get_presigned_url(key)
        return redirect(url)
    except Exception as e:
        return jsonify({"error": f"Could not retrieve file: {e}"}), 500


@candidates_bp.route("/api/parse-resumes/<jd_id>", methods=["GET"])
@login_required
def api_parse_resumes(jd_id):
    company_id    = session["company_id"]
    force_rescore = request.args.get("force", "false").lower() == "true"

    try:
        row = fetch_jd_by_thread(jd_id, company_id)
        if not row:
            return jsonify({"error": "Job Description not found"}), 404

        jd_data = row[0]
        if isinstance(jd_data, str):
            jd_data = json.loads(jd_data)

        if not force_rescore:
            cached = load_scores(jd_id, company_id)
            if cached:
                return jsonify({
                    "message":    "Resumes ranked successfully",
                    "candidates": cached,
                    "cached":     True,
                })

        all_candidates = list(mongo_collection.find(
            {"jd_id": jd_id, "company_id": company_id},
            {"resume_file": 1, "name": 1, "email": 1, "_id": 0},
        ))

        if not all_candidates:
            return jsonify({"message": "No candidates submitted yet", "candidates": []})

        # Files are downloaded from B2 to a temp dir, parsed, then cleaned up.
        with tempfile.TemporaryDirectory() as tmp_dir:
            candidate_files = []

            for c in all_candidates:
                filename = c["resume_file"]
                local_path = os.path.join(tmp_dir, filename)

                from app.services.storage import _object_key
                key = _object_key(company_id, filename)

                try:
                    download_resume_to_disk(key, local_path)
                    candidate_files.append(
                        (filename, c.get("name"), c.get("email"))
                    )
                except Exception as e:
                    print(f"[R2] Could not download {filename}: {e} — skipping")

            if not candidate_files:
                return jsonify({
                    "error": "No resume files could be retrieved from storage."
                }), 500

            exp_match          = re.search(r"\d+", jd_data.get("experience", "0"))
            required_exp_years = int(exp_match.group()) if exp_match else 0

            ranked_candidates = process_job_resumes(
                jd_description=jd_data.get("summary", ""),
                required_skills=jd_data.get("skills", []),
                required_exp_years=required_exp_years,
                required_keywords=jd_data.get("resumeKeywords", []),
                required_education=[jd_data.get("minimumEducation", "")],
                candidate_files=candidate_files,
                resume_dir=tmp_dir,
                company_id=company_id,
            )

        save_scores(jd_id, company_id, ranked_candidates)

        return jsonify({
            "message":    "Resumes parsed and scored successfully",
            "candidates": ranked_candidates,
            "cached":     False,
        })

    except Exception as e:
        print("Parse Resumes Error:", e)
        return jsonify({"error": str(e)}), 500


@candidates_bp.route("/api/invalidate-scores/<jd_id>", methods=["POST"])
@login_required
def invalidate_scores_route(jd_id):
    try:
        count = invalidate_scores(jd_id, session["company_id"])
        return jsonify({"message": f"Score cache cleared for {count} candidates."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _fetch_jd_with_company(jd_id: str):
    """
    Fetch (form_data, company_id) for a JD without a company filter.
    Used only by the public apply() route which has no session company_id.
    """
    from app.services.db_service import get_db_connection
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT form_data, company_id FROM JobDescriptions WHERE thread_id = %s",
                (jd_id,),
            )
            return cur.fetchone()

# reject_candidate route removed intentionally.
# Rejection will be handled at the interview stage, not at resume review.
# Removing here preserves all candidate applications in MongoDB.