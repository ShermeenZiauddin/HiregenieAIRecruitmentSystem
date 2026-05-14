import os
from flask import Blueprint, jsonify, request, session
from app.services.auth_service import login_required
from app.services.interview_service import (
    approve_candidate, fetch_approved_candidates,
    fetch_approved_candidate_by_id, schedule_interview,
    fetch_interviews, fetch_todays_interviews,
    reschedule_interview, cancel_interview,
    mark_email_sent, count_summary, mark_interview_conducted,
    set_interview_result, fetch_onboarding_candidates,
    update_onboarding_salary, mark_offer_sent, mark_onboarding_doc_sent,
    cancel_onboarding,
    fetch_jd_salary_range, update_joining_date
)
from app.services.email_service import send_interview_invite, send_offer_letter
from app.services.user_service import get_user_by_id
from openai import OpenAI

interviews_bp = Blueprint("interviews", __name__)

#approve a candidate for interview
@interviews_bp.route("/api/approve-candidate", methods=["POST"])
@login_required
def api_approve_candidate():
    data = request.get_json()
    try:
        result = approve_candidate(
            company_id      = session["company_id"],
            jd_id           = data["jd_id"],
            candidate_name  = data["candidate_name"],
            candidate_email = data["candidate_email"],
            job_title       = data.get("job_title", ""),
            resume_file     = data.get("resume_file", ""),
            final_score     = data.get("final_score", 0),
            approved_by     = session["user_id"],
        )
        return jsonify({"message": "Candidate approved!", "candidate": result})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Fetch approved candidates
@interviews_bp.route("/api/approved-candidates", methods=["GET"])
@login_required
def api_approved_candidates():
    try:
        candidates = fetch_approved_candidates(session["company_id"])
        return jsonify(candidates)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Schedule interview
@interviews_bp.route("/api/schedule-interview", methods=["POST"])
@login_required
def api_schedule_interview():
    data             = request.get_json()
    company_id       = session["company_id"]
    interviewer_id   = session["user_id"]
    interviewer_name = session.get("name", "HR Team")

    try:
        result = schedule_interview(
            company_id       = company_id,
            candidate_id     = data["candidate_id"],
            jd_id            = data["jd_id"],
            interview_date   = data["interview_date"],
            interview_time   = data["interview_time"],
            meeting_type     = data.get("meeting_type", "video"),
            interviewer_id   = interviewer_id,
            interviewer_name = interviewer_name,
            notes            = data.get("notes", ""),
        )

        candidate    = fetch_approved_candidate_by_id(data["candidate_id"], company_id)
        company_name = session.get("company_name", "HireGenie")

        try:
            send_interview_invite(
                to_email         = candidate["candidate_email"],
                to_name          = candidate["candidate_name"],
                job_title        = candidate["job_title"],
                interview_date   = data["interview_date"],
                interview_time   = data["interview_time"],
                meeting_type     = data.get("meeting_type", "video"),
                interviewer_name = interviewer_name,
                company_name     = company_name,
                meeting_link     = result.get("meeting_link"),
                is_reschedule    = False,
            )
            mark_email_sent(result["id"])
            email_status = "sent"
        except Exception as e:
            print(f"[Email] Failed to send invite: {e}")
            email_status = "failed"

        # Notify team of new interview scheduled
        try:
            from app.routes.notifications import create_notification
            cname    = candidate.get("candidate_name", "A candidate")
            jtitle   = candidate.get("job_title", "a position")
            idate    = data["interview_date"]
            itime    = data["interview_time"]
            create_notification(
                company_id=company_id,
                type_="interview",
                title="Interview scheduled",
                message=f"{cname} ({jtitle}) — {idate} at {itime}.",
                user_id=interviewer_id,
            )
        except Exception as _ne:
            print("Notification error (schedule_interview):", _ne)

        return jsonify({
            "message":      "Interview scheduled successfully!",
            "interview_id": result["id"],
            "meeting_link": result.get("meeting_link"),
            "email_status": email_status,
        })

    except ValueError as e:
        return jsonify({"error": str(e)}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Fetch all interviews
@interviews_bp.route("/api/interviews", methods=["GET"])
@login_required
def api_get_interviews():
    try:
        interviews = fetch_interviews(session["company_id"])
        summary    = count_summary(session["company_id"])
        today      = fetch_todays_interviews(session["company_id"])
        return jsonify({
            "interviews": interviews,
            "summary":    summary,
            "today":      today,
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Reschedule interview
@interviews_bp.route("/api/reschedule-interview/<int:interview_id>", methods=["POST"])
@login_required
def api_reschedule_interview(interview_id):
    data         = request.get_json()
    company_id   = session["company_id"]
    interviewer_name = session.get("name", "HR Team")
    company_name     = session.get("company_name", "HireGenie")

    try:
        result = reschedule_interview(
            interview_id   = interview_id,
            company_id     = company_id,
            new_date       = data["interview_date"],
            new_time       = data["interview_time"],
            new_type       = data.get("meeting_type", "video"),
            interviewer_id = session["user_id"],
        )

        interviews = fetch_interviews(company_id)
        iv = next((i for i in interviews if i["id"] == interview_id), None)

        email_status = "skipped"
        if iv:
            try:
                send_interview_invite(
                    to_email         = iv["candidate_email"],
                    to_name          = iv["candidate_name"],
                    job_title        = iv["job_title"],
                    interview_date   = data["interview_date"],
                    interview_time   = data["interview_time"],
                    meeting_type     = data.get("meeting_type", "video"),
                    interviewer_name = interviewer_name,
                    company_name     = company_name,
                    meeting_link     = result.get("meeting_link"),
                    is_reschedule    = True,
                )
                mark_email_sent(interview_id)
                email_status = "sent"
            except Exception as e:
                print(f"[Email] Reschedule email failed: {e}")
                email_status = "failed"

        return jsonify({
            "message":      "Interview rescheduled!",
            "meeting_link": result.get("meeting_link"),
            "email_status": email_status,
        })
    except ValueError as e:
        return jsonify({"error": str(e)}), 409
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#cancel interview
@interviews_bp.route("/api/cancel-interview/<int:interview_id>", methods=["POST"])
@login_required
def api_cancel_interview(interview_id):
    try:
        cancel_interview(interview_id, session["company_id"])
        return jsonify({"message": "Interview cancelled."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Mark interview as conducted
@interviews_bp.route("/api/mark-conducted/<int:interview_id>", methods=["POST"])
@login_required
def api_mark_conducted(interview_id):
    try:
        mark_interview_conducted(interview_id, session["company_id"])
        return jsonify({"message": "Interview marked as conducted!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# generate interview qs
@interviews_bp.route("/api/interview-questions", methods=["POST"])
@login_required
def api_interview_questions():
    data      = request.get_json()
    job_title = data.get("job_title", "Software Engineer")
    client    = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{
                "role": "system",
                "content": (
                    "You are an expert technical interviewer. "
                    "Generate exactly 10 interview questions for the given job title. "
                    "Mix technical, behavioral, and situational questions. "
                    "Return ONLY a JSON array of strings — no markdown, no explanation. "
                    "Example: [\"Question 1\", \"Question 2\", ...]"
                )
            }, {
                "role": "user",
                "content": f"Generate 10 interview questions for: {job_title}"
            }],
            max_tokens=800,
            temperature=0.7,
        )

        import json
        raw  = response.choices[0].message.content.strip()
        raw  = raw.replace("```json", "").replace("```", "").strip()
        questions = json.loads(raw)

        return jsonify({"questions": questions, "job_title": job_title})

    except Exception as e:
        return jsonify({"error": str(e)}), 500

# interview-results
@interviews_bp.route("/api/interview-result/<int:interview_id>", methods=["POST"])
@login_required
def api_set_interview_result(interview_id):
    data = request.get_json()
    result = data.get("result")  # "approved" or "rejected"
    if result not in ("approved", "rejected"):
        return jsonify({"error": "Invalid result. Use 'approved' or 'rejected'."}), 400
    try:
        set_interview_result(interview_id, session["company_id"], result)
        return jsonify({"message": f"Candidate {result}."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#fetch onboarding candidates
@interviews_bp.route("/api/onboarding-candidates", methods=["GET"])
@login_required
def api_onboarding_candidates():
    try:
        candidates = fetch_onboarding_candidates(session["company_id"])
        return jsonify(candidates)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Update salary for onboarding candidate
@interviews_bp.route("/api/onboarding-salary/<int:candidate_id>", methods=["POST"])
@login_required
def api_update_salary(candidate_id):
    data = request.get_json()
    salary = data.get("salary")
    try:
        update_onboarding_salary(candidate_id, session["company_id"], salary)
        return jsonify({"message": "Salary updated."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Update joining date for onboarding candidate
@interviews_bp.route("/api/onboarding-joining-date/<int:candidate_id>", methods=["POST"])
@login_required
def api_update_joining_date(candidate_id):
    data = request.get_json()
    joining_date = data.get("joining_date")
    try:
        update_joining_date(candidate_id, session["company_id"], joining_date)
        return jsonify({"message": "Joining date updated."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Cancel onboarding
@interviews_bp.route("/api/cancel-onboarding/<int:candidate_id>", methods=["POST"])
@login_required
def api_cancel_onboarding(candidate_id):
    try:
        cancel_onboarding(candidate_id, session["company_id"])
        return jsonify({"message": "Candidate removed from onboarding."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Send offer letter to all onboarding candidates
@interviews_bp.route("/api/send-offer-letters", methods=["POST"])
@login_required
def api_send_offer_letters():
    company_id   = session["company_id"]
    company_name = session.get("company_name", "HireGenie")
    try:
        candidates = fetch_onboarding_candidates(company_id)
        sent, failed = [], []
        for c in candidates:
            if c.get("offer_sent"):
                continue  # skip already sent
            try:
                send_offer_letter(
                    to_email     = c["candidate_email"],
                    to_name      = c["candidate_name"],
                    job_title    = c["job_title"],
                    salary       = c.get("onboarding_salary"),
                    company_name = company_name,
                    joining_date = c.get("joining_date"),
                )
                mark_offer_sent(c["id"], company_id)
                sent.append(c["candidate_name"])
            except Exception as e:
                failed.append({"name": c["candidate_name"], "error": str(e)})
        return jsonify({"sent": sent, "failed": failed})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


#Send offer letter to single candidate
@interviews_bp.route("/api/send-offer-letter/<int:candidate_id>", methods=["POST"])
@login_required
def api_send_single_offer(candidate_id):
    company_id   = session["company_id"]
    company_name = session.get("company_name", "HireGenie")
    try:
        candidate = fetch_approved_candidate_by_id(candidate_id, company_id)
        if not candidate:
            return jsonify({"error": "Candidate not found."}), 404
        onboarding = fetch_onboarding_candidates(company_id)
        c = next((x for x in onboarding if x["id"] == candidate_id), None)
        salary       = c.get("onboarding_salary") if c else None
        joining_date = c.get("joining_date") if c else None
        send_offer_letter(
            to_email     = candidate["candidate_email"],
            to_name      = candidate["candidate_name"],
            job_title    = candidate["job_title"],
            salary       = salary,
            company_name = company_name,
            joining_date = joining_date,
        )
        mark_offer_sent(candidate_id, company_id)
        return jsonify({"message": "Offer letter sent!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Generate AI onboarding document
@interviews_bp.route("/api/generate-onboarding-doc", methods=["POST"])
@login_required
def api_generate_onboarding_doc():
    from openai import OpenAI

    from app.services.db_service import get_onboarding_template_key
    from app.services.knowledge_service import _extract_text as _extract_template_text
    from app.services.storage import download_onboarding_template_bytes

    data             = request.get_json()
    candidate_name   = data.get("candidate_name", "")
    job_title        = data.get("job_title", "")
    salary           = data.get("salary", "")
    joining_date     = data.get("joining_date", "")
    company_name     = session.get("company_name", "HireGenie")
    company_id       = session.get("company_id")

    # ── Template priority ──────────────────────────────────────────────────
    # 1. Explicitly provided by user in the UI (highest priority)
    # 2. Uploaded via Settings → stored in B2, downloaded + extracted here
    # 3. AI-generated default (fallback when neither exists)
    ui_template = data.get("template_content", "").strip()
    if len(ui_template) > 50:
        template_content = ui_template
    else:
        # Try to fetch the company's settings-uploaded template from B2
        b2_key, b2_filename = get_onboarding_template_key(company_id)
        if b2_key and b2_filename:
            try:
                file_bytes = download_onboarding_template_bytes(b2_key)
                template_content = _extract_template_text(file_bytes, b2_filename)
            except Exception as _te:
                print(f"[OnboardingDoc] Could not fetch template from B2: {_te}")
                template_content = ""
        else:
            template_content = ""

    salary_str       = f"PKR {int(float(salary)):,}/month" if salary else "As per offer letter"
    start_date_str   = joining_date if joining_date else "To be confirmed by HR"

    MAX_TEMPLATE_CHARS = 6000
    if template_content and len(template_content) > MAX_TEMPLATE_CHARS:
        template_content = template_content[:MAX_TEMPLATE_CHARS] + "\n\n[Template truncated]"

    if template_content and len(template_content.strip()) > 50:
        system_prompt = (
            "You are an HR document specialist. The user has provided a company onboarding template. "
            "Fill in the template with the given employee details, replacing any placeholder text, "
            "blanks, or [FIELD] markers with the actual values. Keep the original structure and tone. "
            "Return only the completed document, no extra commentary. "
            "Use markdown formatting: use ## for section headings (e.g. ## Salary), "
            "**bold** for key names, values, and important terms. "
            "Use plain dash bullet points (- item) for lists."
        )
        user_content = (
            f"Employee Name: {candidate_name}\n"
            f"Job Title: {job_title}\n"
            f"Monthly Salary: {salary_str}\n"
            f"Start Date: {start_date_str}\n"
            f"Company: {company_name}\n\n"
            f"Template:\n\n{template_content}"
        )
    else:
        system_prompt = (
            "You are an expert HR document specialist. Generate a warm, professional, personalized "
            "onboarding welcome document for a new employee. Include: personalized welcome message, "
            "role overview, first-week schedule outline, key HR contacts section, "
            "and a brief company culture note. Keep it 350-450 words, professional but warm. "
            "Use markdown formatting: ## for section headings (e.g. ## Your Role, ## First Week), "
            "**bold** for key names, dates, and important terms. "
            "Use plain dash bullet points (- item) for lists."
        )
        user_content = (
            f"Generate an onboarding document for:\n"
            f"- Name: {candidate_name}\n"
            f"- Job Title: {job_title}\n"
            f"- Monthly Salary: {salary_str}\n"
            f"- Start Date: {start_date_str}\n"
            f"- Company: {company_name}"
        )

    try:
        client   = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user",   "content": user_content},
            ],
            max_tokens=800,
            temperature=0.6,
        )
        document = response.choices[0].message.content.strip()
        return jsonify({"document": document})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# onboarding email to candidate
@interviews_bp.route("/api/send-onboarding-email", methods=["POST"])
@login_required
def api_send_onboarding_email():
    data          = request.get_json()
    candidate_id  = data.get("candidate_id")
    document_text = data.get("document_text", "")
    company_id    = session["company_id"]
    company_name  = session.get("company_name", "HireGenie")

    if not candidate_id or not document_text:
        return jsonify({"error": "candidate_id and document_text are required"}), 400

    candidate = fetch_approved_candidate_by_id(candidate_id, company_id)
    if not candidate:
        return jsonify({"error": "Candidate not found"}), 404

    onboarding = fetch_onboarding_candidates(company_id)
    c = next((x for x in onboarding if x["id"] == candidate_id), None)
    salary = c.get("onboarding_salary") if c else None

    try:
        from app.services.email_service import send_onboarding_email
        joining_date = c.get("joining_date") if c else None
        send_onboarding_email(
            to_email      = candidate["candidate_email"],
            to_name       = candidate["candidate_name"],
            job_title     = candidate["job_title"],
            salary        = salary,
            company_name  = company_name,
            document_text = document_text,
            joining_date  = joining_date,
        )
        mark_onboarding_doc_sent(candidate_id, company_id)
        return jsonify({"message": "Onboarding email sent!"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500