from flask import Blueprint, redirect, render_template, abort, session, request, jsonify

from app.services.auth_service import login_required
from app.services.db_service import fetch_dashboard_stats, save_google_token, get_google_token
from app.extensions import mongo_collection

views_bp = Blueprint("views", __name__)


@views_bp.route("/")
def root():
    return redirect("/login")


@views_bp.route("/dashboard")
@login_required
def dashboard():
    company_id = session.get("company_id")

    stats = fetch_dashboard_stats(company_id)

    try:
        total_candidates = mongo_collection.count_documents({"company_id": company_id})
    except Exception:
        total_candidates = 0

    applied    = total_candidates
    screening  = stats["total_approved"]
    interview  = stats["interviews_scheduled"] + stats["interviews_completed"]
    bar_max    = max(applied, screening, interview, 1)

    pipeline = [
        {
            "stage": "Applied",
            "count": applied,
            "pct": round((applied / bar_max) * 100),
            "color": "bg-blue-500",
        },
        {
            "stage": "Screening",
            "count": screening,
            "pct": round((screening / bar_max) * 100),
            "color": "bg-purple-500",
        },
        {
            "stage": "Interview",
            "count": interview,
            "pct": round((interview / bar_max) * 100),
            "color": "bg-pink-500",
        },
    ]

    return render_template(
        "dashboard.html",
        title="Dashboard",
        total_candidates=total_candidates,
        active_jobs=stats["active_jobs"],
        interviews_today=stats["interviews_today"],
        approved_this_month=stats["approved_this_month"],
        pipeline=pipeline,
        recent_activity=stats["recent_activity"],
    )


@views_bp.route("/api/recent-activity")
@login_required
def api_recent_activity():
    company_id = session.get("company_id")
    stats = fetch_dashboard_stats(company_id)
    return jsonify({"activity": stats["recent_activity"]})


@views_bp.route("/parse-resume")
@login_required
def parse_resume():
    return render_template("parse_resume.html", title="Parse Resume")


@views_bp.route("/onboarding")
@login_required
def onboarding():
    return render_template("onboarding.html", title="Onboarding")


@views_bp.route("/scheduled-interview")
@login_required
def scheduled_interviews():
    return render_template("scheduled_interview.html", title="Scheduled Interviews")


@views_bp.route("/monitor-jobpost")
@login_required
def monitor_jobs():
    return render_template("monitor_jobpost.html", title="Monitor Jobs")



@views_bp.route("/setup-knowledge")
@login_required
def setup_knowledge():
    """First-time onboarding wizard for new companies."""
    # If they somehow land here without fresh_register, redirect to dashboard
    return render_template("setup_knowledge.html", title="Set Up Your Knowledge Base")

@views_bp.route("/settings")
@login_required
def settings():
    import os
    linkedin_connected = False
    try:
        from app.services.db_service import get_linkedin_credentials
        token, _ = get_linkedin_credentials(session["company_id"])
        linkedin_connected = bool(token)
    except Exception as e:
        print("settings: could not fetch linkedin credentials:", e)

    _root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    def _abs(p):
        return p if (not p or os.path.isabs(p)) else os.path.normpath(os.path.join(_root, p))

    google_meet_connected = bool(get_google_token(session.get("company_id")))
    google_just_connected = request.args.get("google_connected") == "1"

    return render_template("settings.html", title="Settings",
                           linkedin_connected=linkedin_connected,
                           google_meet_connected=google_meet_connected,
                           google_just_connected=google_just_connected)

@views_bp.route("/test-404")
@login_required
def test_404():
    abort(404)

@views_bp.route("/admin/google-auth")
@login_required
def google_auth_start():
    """Step 1: Redirect admin to Google OAuth consent screen."""
    import os, json as _json, urllib.parse, uuid as _uuid

    _root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    def _abs(p):
        return p if (not p or os.path.isabs(p)) else os.path.normpath(os.path.join(_root, p))

    secrets_path = _abs("client_secret.json")  # written at startup from GOOGLE_CLIENT_SECRET_JSON env var

    if not os.path.exists(secrets_path):
        return f"client_secrets file not found at: {secrets_path}", 400
    try:
        with open(secrets_path) as f:
            secrets = _json.load(f)
        client_id = (secrets.get("web") or secrets.get("installed"))["client_id"]

        # Build redirect_uri, respecting X-Forwarded-Proto set by reverse proxies
        # (HuggingFace Spaces, nginx, etc.) so https:// is used on live servers
        # while http://localhost still works in local dev automatically.
        _scheme = request.headers.get("X-Forwarded-Proto", request.scheme)
        redirect_uri = f"{_scheme}://{request.host}/admin/google-callback"

        state = str(_uuid.uuid4())
        state_path = _abs("auth/oauth.state")
        os.makedirs(_abs("auth"), exist_ok=True)
        with open(state_path, "w") as f:
            _json.dump({"state": state, "redirect_uri": redirect_uri}, f)

        print(f"[Google OAuth] Starting flow, redirect_uri={redirect_uri}, state_path={state_path}")
        params = {
            "client_id":     client_id,
            "redirect_uri":  redirect_uri,
            "response_type": "code",
            "scope":         "https://www.googleapis.com/auth/calendar",
            "access_type":   "offline",
            "prompt":        "consent",
            "state":         state,
        }
        auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
        return redirect(auth_url)
    except Exception as e:
        return f"OAuth setup error: {e}", 500


@views_bp.route("/admin/google-callback")
def google_auth_callback():
    """Step 2: Exchange code for token.
    NOTE: No @login_required here — the session cookie may not survive the
    cross-origin redirect from Google (SameSite=Lax browser policy).
    Security is provided by the `state` parameter validated against the
    state file written in step 1.
    """
    import os, json as _json, requests as _requests, datetime as _dt

    # Resolve all paths relative to the project root (where app.py lives),
    # NOT relative to cwd — these can differ depending on how Flask is started.
    _root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

    def _abs(p):
        """Make a path absolute, anchored to project root if relative."""
        if not p:
            return p
        return p if os.path.isabs(p) else os.path.normpath(os.path.join(_root, p))

    secrets_path = _abs("client_secret.json")  # written at startup from GOOGLE_CLIENT_SECRET_JSON env var
    # state file lives next to the project root temporarily during OAuth handshake
    state_path   = _abs("auth/oauth.state")
    code         = request.args.get("code")
    state        = request.args.get("state")
    error        = request.args.get("error")

    print(f"[Google OAuth] secrets_path={secrets_path!r} exists={os.path.exists(secrets_path)}")
    print(f"[Google OAuth] state_path={state_path!r} exists={os.path.exists(state_path)}")

    if error:
        return f"Google denied access: {error}", 400
    if not code:
        return "No authorization code received from Google.", 400

    # Validate state token from file (session-independent CSRF protection)
    try:
        with open(state_path) as f:
            saved = _json.load(f)
    except Exception as e:
        return f"OAuth state missing or expired ({e}). Please try connecting again from Settings.", 400

    if not state or state != saved.get("state"):
        return "Invalid OAuth state. Please try connecting again from Settings.", 400

    # Read the redirect_uri we sent in step 1 — must be identical for Google
    redirect_uri = saved.get("redirect_uri") or request.base_url

    # Clean up state file immediately
    try:
        os.remove(state_path)
    except Exception:
        pass

    try:
        with open(secrets_path) as f:
            secrets = _json.load(f)
        client_id     = (secrets.get("web") or secrets.get("installed"))["client_id"]
        client_secret = (secrets.get("web") or secrets.get("installed"))["client_secret"]

        print(f"[Google OAuth] code={code[:10]}... redirect_uri={redirect_uri}")

        resp = _requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code":          code,
                "client_id":     client_id,
                "client_secret": client_secret,
                "redirect_uri":  redirect_uri,
                "grant_type":    "authorization_code",
            },
        )
        token_data = resp.json()
        print(f"[Google OAuth] token response keys: {list(token_data.keys())}")
        if "error" in token_data:
            return f"Token exchange failed: {token_data}", 400

        expires_in = token_data.get("expires_in", 3600)
        expiry = (_dt.datetime.utcnow() + _dt.timedelta(seconds=expires_in)).strftime("%Y-%m-%dT%H:%M:%SZ")
        token_json = {
            "token":         token_data.get("access_token"),
            "refresh_token": token_data.get("refresh_token"),
            "token_uri":     "https://oauth2.googleapis.com/token",
            "client_id":     client_id,
            "client_secret": client_secret,
            "scopes":        ["https://www.googleapis.com/auth/calendar"],
            "expiry":        expiry,
        }
        # ── Save token to DB (production-safe, no file needed) ──────────────
        company_id = session.get("company_id")
        save_google_token(company_id, _json.dumps(token_json))
        print(f"[Google Meet] Token saved to DB for company_id={company_id}")
        return redirect("/settings?google_connected=1")
    except Exception as e:
        return f"OAuth callback error: {e}", 500

@views_bp.route("/admin/test-meet")
@login_required
def test_meet_link():
    """Diagnostic route — tests the full Google Meet link generation end-to-end.
    Visit /admin/test-meet in the browser while logged in to see exactly what's happening.
    Remove this route before deploying to production.
    """
    import os, json as _json
    from datetime import datetime, timedelta

    token_path = os.environ.get("GOOGLE_TOKEN_JSON", "google_token.json")
    lines = []

    lines.append(f"<h2>Google Meet Diagnostics</h2>")
    lines.append(f"<pre>")
    lines.append(f"GOOGLE_TOKEN_JSON env  = {os.environ.get('GOOGLE_TOKEN_JSON', '(not set, using default)')}")
    lines.append(f"token_path resolved    = {token_path}")
    lines.append(f"token file exists      = {os.path.exists(token_path)}")

    if not os.path.exists(token_path):
        lines.append("\n❌ Token file not found. Go to Settings and click 'Connect Google Account'.")
        lines.append("</pre>")
        return "\n".join(lines)

    try:
        with open(token_path) as f:
            tok = _json.load(f)
        lines.append(f"token file keys        = {list(tok.keys())}")
        lines.append(f"has access_token       = {bool(tok.get('token'))}")
        lines.append(f"has refresh_token      = {bool(tok.get('refresh_token'))}")
        lines.append(f"expiry                 = {tok.get('expiry', '(missing)')}")
    except Exception as e:
        lines.append(f"\n❌ Could not read token file: {e}")
        lines.append("</pre>")
        return "\n".join(lines)

    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        import uuid

        creds = Credentials.from_authorized_user_file(
            token_path, scopes=["https://www.googleapis.com/auth/calendar"]
        )
        lines.append(f"creds.valid            = {creds.valid}")
        lines.append(f"creds.expired          = {creds.expired}")
        lines.append(f"creds.has_refresh      = {bool(creds.refresh_token)}")

        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            lines.append("✅ Token refreshed successfully")

        if not creds.valid:
            lines.append("\n❌ Credentials invalid after refresh attempt. Reconnect from Settings.")
            lines.append("</pre>")
            return "\n".join(lines)

        service = build("calendar", "v3", credentials=creds)
        lines.append("✅ Calendar service built OK")

        start_dt = datetime.utcnow() + timedelta(days=1)
        end_dt   = start_dt + timedelta(hours=1)
        event = {
            "summary": "HireGenie Diagnostic Test",
            "conferenceData": {
                "createRequest": {
                    "requestId": str(uuid.uuid4()),
                    "conferenceSolutionKey": {"type": "hangoutsMeet"},
                }
            },
            "start": {"dateTime": start_dt.isoformat(), "timeZone": "Asia/Karachi"},
            "end":   {"dateTime": end_dt.isoformat(),   "timeZone": "Asia/Karachi"},
        }
        created = service.events().insert(
            calendarId="primary", body=event, conferenceDataVersion=1
        ).execute()

        lines.append(f"✅ Calendar event created: id={created.get('id')}")
        lines.append(f"hangoutLink            = {created.get('hangoutLink', '(none)')}")
        conf = created.get("conferenceData", {})
        lines.append(f"conferenceData keys    = {list(conf.keys())}")
        lines.append(f"entryPoints            = {conf.get('entryPoints', [])}")
        lines.append(f"createRequest status   = {conf.get('createRequest', {}).get('status', {})}")

        meet_url = created.get("hangoutLink")
        for ep in conf.get("entryPoints", []):
            if ep.get("entryPointType") == "video":
                meet_url = ep["uri"]
                break

        if meet_url:
            lines.append(f"\n✅ SUCCESS — Meet link: <a href='{meet_url}'>{meet_url}</a>")
        else:
            lines.append("\n❌ PROBLEM: Event created but NO Meet link returned.")
            lines.append("This means your Google/Workspace account has Meet disabled.")
            lines.append("Solution: Use a personal Gmail account (not a school/org account)")
            lines.append("OR ask your Workspace admin to enable Google Meet for your domain.")

        # Clean up test event
        try:
            service.events().delete(calendarId="primary", eventId=created["id"]).execute()
            lines.append("(Test event deleted from your calendar)")
        except Exception:
            pass

    except Exception as e:
        lines.append(f"\n❌ Error: {e}")

    lines.append("</pre>")
    return "\n".join(lines)