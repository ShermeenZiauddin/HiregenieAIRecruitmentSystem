import json
from datetime import datetime

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for
from ai.jd_backend import chatbot

from app.services.auth_service import init_session, login_required, generate_thread_id
from app.services.db_service import (
    delete_jd,
    fetch_all_jds,
    fetch_jd_by_thread,
    fetch_posted_jds,
    mark_jd_as_posted,
    upsert_jd,
    save_linkedin_credentials,
    get_linkedin_credentials,
)
from app.services.linkedin_service import (
    get_auth_url, exchange_code_for_token, get_user_urn, post_job_to_linkedin
)
from app.services.pinecone_service import upsert_jd_to_pinecone
from app.services.score_cache import invalidate_scores
from app.extensions import mongo_collection

jd_bp = Blueprint("jd", __name__)



@jd_bp.route("/generate-jd")
@login_required
def generate_jd():
    # If user is loading a specific existing JD (sidebar click), honour that id.
    # Otherwise always mint a fresh thread_id so a new visit never inherits the
    # previous session's id and accidentally overwrites that JD.
    requested = request.args.get("thread_id", "").strip()
    if requested:
        session["thread_id"] = requested
    else:
        session["thread_id"] = generate_thread_id()

    return render_template(
        "generate_jd.html",
        threads=fetch_all_jds(session["company_id"]),
        current_thread=session["thread_id"],
        jd_data=None,
    )


@jd_bp.route("/new_chat")
@login_required
def new_chat():
    session["thread_id"] = generate_thread_id()
    return redirect(url_for("jd.generate_jd") + "?new=1")


# JD Generation
@jd_bp.route("/api/generate_jd", methods=["POST"])
@login_required
def api_generate_jd():
    data        = request.get_json()
    user_prompt = data.get("prompt", "").strip()

    if not user_prompt:
        return jsonify({"error": "Prompt is required"}), 400

    thread_id = session.get("thread_id")
    config    = {"configurable": {"thread_id": thread_id}}

    try:
        response_state = chatbot.invoke(
            {
                "user_prompt": user_prompt,
                "company_id":  session["company_id"],   # ← scopes Pinecone retrieval
            },
            config=config,
        )
        final_jd = response_state.get("final_jd")
        if not final_jd:
            return jsonify({"error": "No JD generated"}), 500

        return jsonify({"jd": final_jd.dict()})

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# fetch a jd
@jd_bp.route("/api/get_jd/<thread_id>", methods=["GET"])
@login_required
def get_jd(thread_id):
    row = fetch_jd_by_thread(thread_id, session["company_id"])  # scoped
    if not row:
        return jsonify({"error": "Thread not found"}), 404
    return jsonify({"jd": row[0], "posted": row[1]})


# save jd
@jd_bp.route("/save-jd", methods=["POST"])
@login_required
def save_jd():
    try:
        data      = request.json
        # Use the thread_id the frontend sent (editing existing JD),
        # or generate a brand-new one (new JD). Never fall back to whatever
        # happens to be in the session — that's what caused id collisions.
        thread_id = data.get("thread_id") or generate_thread_id()
        session["thread_id"] = thread_id

        # ── Server-side validation ──────────────────────────────────────────
        from datetime import date as _date
        import re as _re

        # Salary min/max: non-negative and min <= max
        try:
            sal_min = float(data.get("salaryMin") or 0)
            sal_max = float(data.get("salaryMax") or 0)
        except (ValueError, TypeError):
            sal_min = sal_max = 0

        if sal_min < 0 or sal_max < 0:
            return jsonify({"error": "Salary values cannot be negative."}), 400

        if data.get("salaryMin") and data.get("salaryMax") and sal_min > sal_max:
            return jsonify({"error": "Minimum salary cannot be greater than maximum salary."}), 400

        # Deadline: must not be in the past
        deadline = data.get("deadline", "")
        if deadline:
            try:
                dl_date = _date.fromisoformat(deadline)
                if dl_date < _date.today():
                    return jsonify({"error": "Application deadline cannot be in the past."}), 400
            except ValueError:
                return jsonify({"error": "Invalid deadline date format."}), 400
        # ───────────────────────────────────────────────────────────────────

        title            = f"{data.get('jobTitle', 'JD')} - {datetime.now().strftime('%d-%m-%Y')}"
        data["apply_link"] = f"/apply/{thread_id}"

        upsert_jd(
            thread_id=thread_id,
            title=title,
            form_json=json.dumps(data),
            company_id=session["company_id"],
        )

        invalidate_scores(jd_id=thread_id, company_id=session["company_id"])

        return jsonify({
            "message":    "JD saved successfully!",
            "thread_id":  thread_id,
            "title":      title,
            "apply_link": data["apply_link"],
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# delete a jd
@jd_bp.route("/delete_thread/<thread_id>", methods=["POST"])
@login_required
def delete_thread(thread_id):
    try:
        delete_jd(thread_id, session["company_id"])  # scoped
    except Exception as e:
        print("Delete Thread Error:", e)
    return redirect(url_for("jd.generate_jd"))

# post a jd
@jd_bp.route("/jd/<thread_id>/mark-posted", methods=["POST"])
@login_required
def mark_posted(thread_id):
    try:
        row = fetch_jd_by_thread(thread_id, session["company_id"])
        if not row:
            return jsonify({"error": "JD not found"}), 404

        form_data = row[0]
        if isinstance(form_data, str):
            form_data = json.loads(form_data)

        # Always mark posted in DB
        mark_jd_as_posted(thread_id, session["company_id"])

        # Always upsert to Pinecone
        upsert_jd_to_pinecone(
            jd_id=thread_id,
            jd=form_data,
            company_id=session["company_id"],
        )

        # Post to LinkedIn if credentials exist (non-blocking)
        linkedin_posted = False
        linkedin_error = None
        token, urn = get_linkedin_credentials(session["company_id"])
        print(f"[LinkedIn] token exists: {bool(token)}, urn: {urn}")
        if token:
            try:
                apply_url    = request.host_url.rstrip("/") + f"/apply/{thread_id}"
                company_name = session.get("company_name", "")
                print(f"[LinkedIn] Attempting post, apply_url: {apply_url}")
                post_job_to_linkedin(token, urn, form_data, apply_url, company_name)
                linkedin_posted = True
                print("[LinkedIn] Post SUCCESS")
            except Exception as li_err:
                import traceback
                linkedin_error = str(li_err)
                print("[LinkedIn] Post FAILED:")
                traceback.print_exc()

        # Notify HR team of new job post
        try:
            from app.routes.notifications import create_notification
            job_title = form_data.get("jobTitle") or form_data.get("role") or "a position"
            create_notification(
                company_id=session["company_id"],
                type_="job_posted",
                title="New job posted",
                message=f"'{job_title}' is now live and accepting applications.",
                user_id=session.get("user_id"),
            )
        except Exception as _ne:
            print("Notification error (mark_posted):", _ne)

        return jsonify({
            "message": "JD marked as posted successfully!",
            "linkedin": linkedin_posted,
            "linkedin_error": linkedin_error,
        }), 200

    except Exception as e:
        import traceback
        traceback.print_exc()
        print("mark_posted error:", e)
        return jsonify({"error": str(e)}), 500


# fetch  posted jds
@jd_bp.route("/posted-jds", methods=["GET"])
@login_required
def get_posted_jds():
    from datetime import date
    today = date.today().isoformat()
    try:
        rows    = fetch_posted_jds(session["company_id"])   # scoped
        jd_list = []
        for thread_id, title, form_data in rows:
            fd = form_data if isinstance(form_data, dict) else json.loads(form_data or "{}")
            deadline = fd.get("deadline", "")
            is_active = not deadline or deadline >= today
            jd_list.append({
                "jd_id":        thread_id,
                "title":        title,
                "deadline":     deadline,
                "is_active":    is_active,
                "applications": mongo_collection.count_documents({
                    "jd_id":      thread_id,
                    "company_id": session["company_id"],
                }),
            })
        return jsonify(jd_list)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
@jd_bp.route("/linkedin/connect")
@login_required
def linkedin_connect():
    """Redirect company to LinkedIn OAuth."""
    return redirect(get_auth_url())


@jd_bp.route("/linkedin/callback")
@login_required
def linkedin_callback():
    code = request.args.get("code")
    if not code:
        return redirect(url_for("views.settings"))

    try:
        token_data   = exchange_code_for_token(code)
        access_token = token_data["access_token"]
        author_urn   = get_user_urn(access_token)
        save_linkedin_credentials(session["company_id"], access_token, author_urn)
    except Exception as e:
        print("LinkedIn callback error:", e)

    return redirect(url_for("views.settings"))

# ── Knowledge Base Upload Routes ───────────────────────────────────────────

@jd_bp.route("/api/knowledge/upload", methods=["POST"])
@login_required
def upload_knowledge_doc():
    """Upload a JD template or onboarding doc to the knowledge base."""
    from app.services.knowledge_service import process_document_async
    doc_type = request.form.get("doc_type", "jd")  # "jd" or "onboarding"
    file = request.files.get("file")
    if not file or not file.filename:
        return jsonify({"error": "No file provided."}), 400
    ext = file.filename.rsplit(".", 1)[-1].lower()
    if ext not in ("pdf", "docx", "doc", "txt"):
        return jsonify({"error": "Only PDF, DOCX, DOC, or TXT files are supported."}), 400
    file_bytes = file.read()
    company_id = session["company_id"]

    # For onboarding docs: enforce one-template-per-company.
    # The old file is deleted from B2 inside process_document_async → knowledge_service.
    # We just need to warn the frontend so it can update its UI.
    replacing = False
    if doc_type == "onboarding":
        from app.services.db_service import get_onboarding_template_key
        existing_key, existing_name = get_onboarding_template_key(company_id)
        replacing = bool(existing_key)

    job_id = process_document_async(
        file_bytes=file_bytes,
        filename=file.filename,
        doc_type=doc_type,
        company_id=company_id,
    )
    return jsonify({
        "job_id": job_id,
        "filename": file.filename,
        "status": "processing",
        "replacing": replacing,   # True if this upload replaces an existing template
    })


@jd_bp.route("/api/knowledge/status/<job_id>", methods=["GET"])
@login_required
def knowledge_job_status(job_id):
    from app.services.knowledge_service import get_job_status
    job = get_job_status(job_id)
    if not job:
        return jsonify({"status": "unknown"}), 404
    return jsonify(job)

# ─────────────────────────────────────────────────────────────────────────────
# ONBOARDING TEMPLATE MANAGEMENT
# ─────────────────────────────────────────────────────────────────────────────

@jd_bp.route("/api/onboarding-template", methods=["GET"])
@login_required
def get_onboarding_template_status():
    """Return whether this company has an onboarding template uploaded."""
    from app.services.db_service import get_onboarding_template_key
    company_id = session["company_id"]
    b2_key, filename = get_onboarding_template_key(company_id)
    if b2_key and filename:
        return jsonify({"has_template": True, "filename": filename})
    return jsonify({"has_template": False, "filename": None})


@jd_bp.route("/api/onboarding-template", methods=["DELETE"])
@login_required
def delete_onboarding_template_route():
    """Delete this company's onboarding template from B2 and clear DB record."""
    from app.services.db_service import get_onboarding_template_key, clear_onboarding_template_key
    from app.services.storage import delete_onboarding_template, onboarding_template_exists
    company_id = session["company_id"]
    b2_key, filename = get_onboarding_template_key(company_id)
    if not b2_key:
        return jsonify({"error": "No template found."}), 404
    try:
        if onboarding_template_exists(b2_key):
            delete_onboarding_template(b2_key)
        clear_onboarding_template_key(company_id)
        return jsonify({"message": f"Template '{filename}' deleted."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# JD ANALYTICS API
# ─────────────────────────────────────────────────────────────────────────────

@jd_bp.route("/api/jd-analytics", methods=["GET"])
@login_required
def get_jd_analytics():
    """Return full analytics for all posted JDs (views, clicks, applications, suggestions)."""
    import json as _json
    from datetime import date

    from app.services.db_service import fetch_jd_analytics

    today = date.today().isoformat()
    rows  = fetch_jd_analytics(session["company_id"])
    result = []
    for thread_id, title, form_data, created_at, views, clicks in rows:
        fd = form_data if isinstance(form_data, dict) else _json.loads(form_data or "{}")
        deadline  = fd.get("deadline", "")
        is_active = not deadline or deadline >= today

        app_count = mongo_collection.count_documents({
            "jd_id":      thread_id,
            "company_id": session["company_id"],
        })

        click_rate = round((clicks / views * 100), 1) if views > 0 else 0.0

        # Build AI suggestion
        suggestion = None
        if is_active and app_count < 5 and views > 50:
            suggestion = "Low application rate despite good views. Try refining the job title or requirements."
        elif is_active and views < 20:
            suggestion = "Low visibility. Share this posting on LinkedIn or other channels to increase reach."
        elif not is_active and app_count < 3:
            suggestion = "This expired job received fewer than 3 applications. Consider reposting with a new deadline."

        result.append({
            "jd_id":       thread_id,
            "title":       title,
            "deadline":    deadline,
            "is_active":   is_active,
            "views":       views,
            "clicks":      clicks,
            "click_rate":  click_rate,
            "applications": app_count,
            "suggestion":  suggestion,
            "posted_date": created_at.strftime("%d %b %Y") if created_at else "",
        })
    return jsonify(result)


@jd_bp.route("/api/jd/<thread_id>/track-view", methods=["POST"])
def track_jd_view(thread_id):
    """Called when the apply page is loaded (no auth needed – public page)."""
    from app.services.db_service import increment_jd_view, fetch_jd_by_thread
    try:
        # We need the company_id for this JD
        from app.services.db_service import get_db_connection
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT company_id FROM JobDescriptions WHERE thread_id = %s",
                    (thread_id,),
                )
                row = cur.fetchone()
        if row:
            increment_jd_view(thread_id, row[0])
    except Exception as e:
        print("track_jd_view error:", e)
    return jsonify({"ok": True})


@jd_bp.route("/api/jd/<thread_id>/track-click", methods=["POST"])
def track_jd_click(thread_id):
    """Called when a user clicks Apply Now on the public apply form."""
    from app.services.db_service import increment_jd_click
    try:
        from app.services.db_service import get_db_connection
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT company_id FROM JobDescriptions WHERE thread_id = %s",
                    (thread_id,),
                )
                row = cur.fetchone()
        if row:
            increment_jd_click(thread_id, row[0])
    except Exception as e:
        print("track_jd_click error:", e)
    return jsonify({"ok": True})


# ─────────────────────────────────────────────────────────────────────────────
# MANUAL WEEKLY REPORT TRIGGER (admin)
# ─────────────────────────────────────────────────────────────────────────────

@jd_bp.route("/api/admin/send-weekly-report", methods=["POST"])
@login_required
def trigger_weekly_report():
    """Manually trigger a weekly report for the logged-in company."""
    from app.services.db_service import fetch_weekly_report_data, save_report_sent
    from app.services.email_service import send_weekly_report_email
    try:
        data  = fetch_weekly_report_data(session["company_id"])
        email = 'saniaushaa20@gmail.com'
        if not email:
            return jsonify({"error": "No company email found."}), 400
        send_weekly_report_email(email, data)
        save_report_sent(session["company_id"])
        return jsonify({"message": f"Weekly report sent to {email}."})
    except Exception as e:
        import traceback
        traceback.print_exc()  # 👈 VERY IMPORTANT
        return jsonify({"error": str(e)}), 500


# ─────────────────────────────────────────────────────────────────────────────
# AI SUGGESTIONS — read today's cached GPT suggestions
# ─────────────────────────────────────────────────────────────────────────────

@jd_bp.route("/api/ai-suggestions", methods=["GET"])
@login_required
def get_ai_suggestions():
    """Return today's cached GPT suggestions for the monitor page."""
    from app.services.ai_monitor import get_today_suggestions_for_company
    try:
        suggestions = get_today_suggestions_for_company(session["company_id"])
        return jsonify(suggestions)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@jd_bp.route("/api/admin/run-ai-monitor", methods=["POST"])
@login_required
def trigger_ai_monitor():
    """Manually trigger the AI monitor for the logged-in company (for testing)."""
    from app.services.ai_monitor import run_ai_monitor_for_company
    try:
        run_ai_monitor_for_company(session["company_id"])
        return jsonify({"message": "AI monitor ran successfully. Check your email and the suggestions panel."})
    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500