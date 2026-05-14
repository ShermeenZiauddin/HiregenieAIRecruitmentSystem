import datetime
import os

from flask import (Blueprint, Response, jsonify, render_template,
                   request, session, stream_with_context)
from langchain_core.messages import AIMessage, HumanMessage
from sendgrid import SendGridAPIClient
from sendgrid.helpers.mail import Mail

from ai.chatbot import chatbot                          # your existing LangGraph chatbot
from app.services.auth_service import login_required
from app.services.chat_service import (
    create_chat_invite, validate_chat_token, get_invite_by_candidate
)
from app.services.interview_service import approve_candidate

chat_bp = Blueprint("chat", __name__)

def _langgraph_stream_to_sse(stream):
    STREAMABLE_NODES = {"greeting_node", "rag_node"}
    ai_response = ""

    for event in stream:
        if not (isinstance(event, tuple) and len(event) >= 1):
            continue

        message_object = event[0]
        metadata       = event[1]
        node_name      = metadata.get("langgraph_node")

        if node_name == "hr_node":
            partial = getattr(message_object, "content", "")
            if isinstance(partial, str) and partial:
                yield f"event: hr_consent\ndata: {partial}\n\n".encode("utf-8")
            continue

        if node_name not in STREAMABLE_NODES:
            continue

        partial = getattr(message_object, "content", "")
        if isinstance(partial, str) and partial:
            ai_response += partial
            yield f"data: {partial}\n\n".encode("utf-8")

    yield f"event: done\ndata: {ai_response}\n\n".encode("utf-8")

# generate chat token
@chat_bp.route("/chat/<token>")
def candidate_chat(token):
    invite = validate_chat_token(token)
    if not invite:
        return render_template("errors/404.html",
                               message="This chat link is invalid or has expired."), 404

    return render_template(
        "chatbot.html",
        token=token,
        candidate_name=invite["candidate_name"],
        jd_title=invite["jd_title"],
    )

# main chat logic stream response
@chat_bp.route("/chat/stream", methods=["POST"])
def chat_stream():
    data       = request.json
    user_input = data.get("query", "").strip()
    token      = data.get("token", "").strip()

    if not user_input or not token:
        return jsonify({"error": "Missing query or token"}), 400

    invite = validate_chat_token(token)
    if not invite:
        return jsonify({"error": "Invalid or expired chat link"}), 403

    thread_id = token

    # Building message history
    state            = chatbot.get_state(config={"configurable": {"thread_id": thread_id}})
    previous_messages = state.values.get("messages", [])

    messages_for_graph = []
    for m in previous_messages:
        if isinstance(m, (HumanMessage, AIMessage)):
            messages_for_graph.append(m)
        else:
            role    = m.get("role")
            content = m.get("content", "")
            messages_for_graph.append(
                HumanMessage(content=content) if role == "user" else AIMessage(content=content)
            )
    messages_for_graph.append(HumanMessage(content=user_input))

    raw_stream = chatbot.stream(
        {"messages": messages_for_graph},
        config={
            "configurable": {"thread_id": thread_id},
            "metadata":     {"thread_id": thread_id},
            "run_name":     "candidate_chat",
        },
        stream_mode="messages",
    )

    return Response(
        stream_with_context(_langgraph_stream_to_sse(raw_stream)),
        mimetype="text/event-stream",
    )


#HR consent reply
@chat_bp.route("/chat/hr-consent-reply", methods=["POST"])
def hr_consent_reply():
    data       = request.json
    choice     = data.get("choice", "").lower()
    token      = data.get("token", "").strip()
    user_email = data.get("email", "").strip()
    user_query = data.get("query", "").strip()

    invite = validate_chat_token(token)
    if not invite:
        return jsonify({"status": "error", "reply": "Invalid token"}), 403

    if choice == "no":
        return jsonify({
            "status": "ok",
            "reply": "Okay, I won't forward your query to HR. Let me know if there's anything else I can help with."
        })

    # Send email to HR
    hr_email = invite.get("hr_email")
    try:
        message = Mail(
            from_email=os.getenv("MAIL_FROM_EMAIL"),
            to_emails=hr_email,
            subject=f"Candidate Query — {invite['jd_title']}",
            html_content=f"""
                <p><strong>Candidate:</strong> {invite['candidate_name']}</p>
                <p><strong>Email:</strong> {user_email or invite['candidate_email']}</p>
                <p><strong>JD:</strong> {invite['jd_title']}</p>
                <p><strong>Query:</strong> {user_query}</p>
                <p><strong>Time:</strong> {datetime.datetime.utcnow()}</p>
            """,
        )
        SendGridAPIClient(os.getenv("SENDGRID_API_KEY")).send(message)
        reply = "Your query has been forwarded to HR. They will get back to you shortly."
    except Exception as e:
        reply = f"Failed to send your query: {str(e)}"

    return jsonify({"status": "ok", "reply": reply})


#chat invite to shortlisted candidate

@chat_bp.route("/api/send-chat-invite", methods=["POST"])
@login_required
def send_chat_invite():
    data            = request.json
    candidate_name  = data.get("name", "").strip()
    candidate_email = data.get("email", "").strip()
    jd_id           = data.get("jd_id", "").strip()
    jd_title        = data.get("jd_title", "").strip()
    final_score     = data.get("final_score", 0)
    resume_file     = data.get("resume_file", "")

    if not all([candidate_name, candidate_email, jd_id]):
        return jsonify({"error": "Missing candidate name, email or jd_id"}), 400

    existing = get_invite_by_candidate(candidate_email, jd_id)
    if existing:
        return jsonify({
            "message": "Invite already sent to this candidate.",
            "already_sent": True,
        })

    try:
        approve_candidate(
            company_id      = session["company_id"],
            jd_id           = jd_id,
            candidate_name  = candidate_name,
            candidate_email = candidate_email,
            job_title       = jd_title,
            resume_file     = resume_file,
            final_score     = final_score,
            approved_by     = session["user_id"],
        )
    except Exception as e:
        print(f"[Approve] Could not save to approved_candidates: {e}")
        # Non-fatal — continue with chat invite

    # ── 3. Create chat invite token ─────────────────────────────
    token = create_chat_invite(
        candidate_name  = candidate_name,
        candidate_email = candidate_email,
        jd_id           = jd_id,
        jd_title        = jd_title,
        company_id      = session["company_id"],
        hr_email        = session["user"],
    )

    #chat link
    from flask import request as req
    chat_url = f"{req.host_url}chat/{token}"

    # Send invite email to candidate
    try:
        message = Mail(
            from_email=os.getenv("MAIL_FROM_EMAIL"),
            to_emails=candidate_email,
            subject=f"You've been shortlisted — {jd_title}",
            html_content=f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">
        Congratulations, {candidate_name}!
      </h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        You have been <strong>shortlisted</strong> for the position of
        <strong>{jd_title}</strong>.
      </p>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        We've set up a dedicated chat assistant to help you with any questions
        about the role, the process, or the organisation.
      </p>
      <div style="text-align:center;margin:28px 0;">
        <a href="{chat_url}"
           style="display:inline-block;padding:12px 28px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">
          Open Chat Assistant
        </a>
      </div>
      <p style="color:#9ca3af;font-size:12px;word-break:break-all;">
        Or copy this link: <a href="{chat_url}" style="color:#4f46e5;">{chat_url}</a>
      </p>
      <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:8px;
                  padding:12px 16px;margin-top:16px;">
        <p style="margin:0;font-size:12px;color:#92400e;">
          ⚠️ This link is personal to you and expires in 7 days.
          Please do not share it with others.
        </p>
      </div>
    </div>
  </div>
</body>
</html>""",
        )
        SendGridAPIClient(os.getenv("SENDGRID_API_KEY")).send(message)
    except Exception as e:
        print(f"[Chat Invite] Email failed for {candidate_email}: {e}")
        return jsonify({
            "message": "Invite created but email failed to send.",
            "token":   token,
            "chat_url": chat_url,
            "email_error": str(e),
        }), 207

    # Notify HR team that a candidate was approved/shortlisted
    try:
        from app.routes.notifications import create_notification
        create_notification(
            company_id=session["company_id"],
            type_="activity",
            title="Candidate shortlisted",
            message=f"{candidate_name} was approved for '{jd_title}' and sent a chat invite.",
            user_id=session.get("user_id"),
        )
    except Exception as _ne:
        print("Notification error (chat invite):", _ne)

    return jsonify({
        "message":  f"Invite sent to {candidate_email}.",
        "chat_url": chat_url,
    })