import uuid
import datetime
from app.services.db_service import get_db_connection


def generate_meet_link(meeting_type: str = "video",
                       interview_date: str = None,
                       interview_time: str = None,
                       candidate_name: str = "",
                       candidate_email: str = "",
                       company_id: int = None) -> str | None:
    """
    Generate a real Google Meet link via Calendar API (OAuth2 user token).

    Prerequisites:
      1. Create a Google Cloud project, enable Calendar API
      2. Create OAuth2 credentials (Desktop app) → download client_secrets.json
      3. Set GOOGLE_CLIENT_SECRETS_JSON=/path/to/client_secrets.json in .env
      4. First run: call /admin/google-auth to complete OAuth flow and store token
      5. Set GOOGLE_TOKEN_JSON=/path/to/token.json in .env

    Falls back to Zoom if configured, otherwise returns None so the
    interview is scheduled without a video link.
    """
    if meeting_type != "video":
        return None

    import os, json as _json

    # Resolve token path to absolute, anchored to project root
    _root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    def _abs(p):
        return p if (not p or os.path.isabs(p)) else os.path.normpath(os.path.join(_root, p))

    # ── Option A: Google Calendar API with OAuth2 user token (DB-backed) ────
    from app.services.db_service import save_google_token, get_google_token

    token_json_str = get_google_token(company_id) if company_id else None
    print(f"[MeetLink] DB token found={bool(token_json_str)} company_id={company_id}")

    if token_json_str:
        try:
            from google.oauth2.credentials import Credentials
            from google.auth.transport.requests import Request
            from googleapiclient.discovery import build
            import json as _json_svc

            creds = Credentials.from_authorized_user_info(
                _json_svc.loads(token_json_str),
                scopes=["https://www.googleapis.com/auth/calendar"]
            )
            print(f"[MeetLink] creds valid={creds.valid} expired={creds.expired} has_refresh={bool(creds.refresh_token)}")

            # Refresh if expired and persist updated token back to DB
            if creds.expired and creds.refresh_token:
                creds.refresh(Request())
                save_google_token(company_id, creds.to_json())
                print("[MeetLink] Token refreshed and saved to DB")

            if not creds.valid:
                raise RuntimeError(
                    "Google credentials are invalid and could not be refreshed. "
                    "Please reconnect from Settings."
                )

            service = build("calendar", "v3", credentials=creds)

            # Build event time from interview_date + interview_time
            start_dt = end_dt = None
            if interview_date and interview_time:
                try:
                    start_dt = datetime.datetime.strptime(
                        f"{interview_date} {interview_time}", "%Y-%m-%d %H:%M"
                    )
                    end_dt = start_dt + datetime.timedelta(hours=1)
                except ValueError:
                    pass
            if not start_dt:
                start_dt = datetime.datetime.utcnow()
                end_dt   = start_dt + datetime.timedelta(hours=1)

            event = {
                "summary": f"HireGenie Interview — {candidate_name}" if candidate_name else "HireGenie Interview",
                "conferenceData": {
                    "createRequest": {
                        "requestId": str(uuid.uuid4()),
                        "conferenceSolutionKey": {"type": "hangoutsMeet"},
                    }
                },
                "start": {"dateTime": start_dt.isoformat(), "timeZone": "Asia/Karachi"},
                "end":   {"dateTime": end_dt.isoformat(),   "timeZone": "Asia/Karachi"},
                # Allow guests to join without the host being present.
                # This is the key setting that stops Google from asking attendees
                # to re-authenticate before they can enter the meeting room.
                "guestsCanJoinWithoutHost": True,
                "guestsCanModifyEvent": False,
                "guestsCanInviteOthers": False,
                "attendees": (
                    [{"email": candidate_email, "responseStatus": "accepted"}]
                    if candidate_email else []
                ),
            }
            created = service.events().insert(
                calendarId="primary", body=event, conferenceDataVersion=1,
            ).execute()

            print(f"[MeetLink] Event created id={created.get('id')}")
            conference   = created.get("conferenceData", {})
            entry_points = conference.get("entryPoints", [])
            print(f"[MeetLink] entryPoints={entry_points}")

            # Try video entry point first
            for ep in entry_points:
                if ep.get("entryPointType") == "video":
                    print(f"[MeetLink] Google Meet created: {ep['uri']}")
                    return ep["uri"]

            # Fall back to hangoutLink on the event itself
            hangout = created.get("hangoutLink")
            if hangout:
                print(f"[MeetLink] Using hangoutLink: {hangout}")
                return hangout

            # Event created but no Meet link returned
            raise RuntimeError(
                "Calendar event was created but no Google Meet link was returned. "
                "Likely cause: your Google/school Workspace account has Meet disabled "
                "by the domain admin, OR the OAuth token needs to be reconnected. "
                f"conferenceData={conference}"
            )

        except RuntimeError:
            raise
        except Exception as e:
            print(f"[MeetLink] Google Calendar API failed: {e}")
            raise RuntimeError(f"Google Meet link generation failed: {e}") from e

    # ── Option B: Zoom ────────────────────────────────────────────────────
    zoom_key    = os.environ.get("ZOOM_API_KEY")
    zoom_secret = os.environ.get("ZOOM_API_SECRET")
    zoom_user   = os.environ.get("ZOOM_USER_EMAIL")
    if zoom_key and zoom_secret and zoom_user:
        try:
            import jwt as pyjwt, time, requests as rq
            payload = {"iss": zoom_key, "exp": int(time.time()) + 60}
            token   = pyjwt.encode(payload, zoom_secret, algorithm="HS256")
            resp    = rq.post(
                f"https://api.zoom.us/v2/users/{zoom_user}/meetings",
                json={"topic": "HireGenie Interview", "type": 1},
                headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
                timeout=10,
            )
            data = resp.json()
            if "join_url" in data:
                return data["join_url"]
        except Exception as e:
            print(f"[MeetLink] Zoom API failed: {e}")

    # ── No integration configured ─────────────────────────────────────────
    print("[MeetLink] No video integration configured. Interview will be in-person or manual link.")
    return None


def approve_candidate(company_id, jd_id, candidate_name, candidate_email,
                      job_title, resume_file, final_score, approved_by):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO approved_candidates
                    (company_id, jd_id, candidate_name, candidate_email,
                     job_title, resume_file, final_score, approved_by)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (company_id, jd_id, candidate_email) DO UPDATE SET
                    candidate_name = EXCLUDED.candidate_name,
                    job_title      = EXCLUDED.job_title,
                    final_score    = EXCLUDED.final_score,
                    approved_at    = NOW()
                RETURNING id, candidate_name, candidate_email, job_title, final_score
            """, (company_id, jd_id, candidate_name, candidate_email,
                  job_title, resume_file, final_score, approved_by))
            row = cur.fetchone()
        conn.commit()
    return {
        "id": row[0], "candidate_name": row[1],
        "candidate_email": row[2], "job_title": row[3], "final_score": float(row[4] or 0)
    }


def fetch_approved_candidates(company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ac.id, ac.candidate_name, ac.candidate_email,
                       ac.job_title, ac.final_score, ac.jd_id,
                       ac.approved_at,
                       COALESCE(
                           (SELECT i2.status
                            FROM interviews i2
                            WHERE i2.candidate_id = ac.id
                              AND i2.company_id   = ac.company_id
                            ORDER BY i2.id DESC
                            LIMIT 1),
                           'not_scheduled'
                       ) AS latest_status
                FROM   approved_candidates ac
                WHERE  ac.company_id = %s
                  -- Exclude candidates already moved to onboarding
                  AND NOT EXISTS (
                      SELECT 1 FROM interviews ix
                      WHERE ix.candidate_id    = ac.id
                        AND ix.company_id      = ac.company_id
                        AND ix.interview_result = 'approved'
                  )
                ORDER  BY ac.approved_at DESC
            """, (company_id,))
            rows = cur.fetchall()

    result = []
    for r in rows:
        latest_status = r[7]
        if latest_status not in ('not_scheduled', 'cancelled'):
            continue
        result.append({
            "id": r[0], "candidate_name": r[1], "candidate_email": r[2],
            "job_title": r[3], "final_score": float(r[4] or 0),
            "jd_id": r[5], "approved_at": str(r[6]),
            "interview_status": latest_status
        })
    return result


def fetch_approved_candidate_by_id(candidate_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, candidate_name, candidate_email, job_title,
                       final_score, jd_id, resume_file
                FROM   approved_candidates
                WHERE  id = %s AND company_id = %s
            """, (candidate_id, company_id))
            row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0], "candidate_name": row[1], "candidate_email": row[2],
        "job_title": row[3], "final_score": float(row[4] or 0),
        "jd_id": row[5], "resume_file": row[6]
    }


# Interview schedule logic
def check_slot_conflict(company_id, interviewer_id, interview_date, interview_time,
                        exclude_id=None):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            sql = """
                SELECT 1 FROM interviews
                WHERE  company_id      = %s
                  AND  interviewer_id  = %s
                  AND  interview_date  = %s
                  AND  interview_time  = %s
                  AND  status NOT IN ('cancelled', 'conducted')
            """
            params = [company_id, interviewer_id, interview_date, interview_time]
            if exclude_id:
                sql += " AND id != %s"
                params.append(exclude_id)
            cur.execute(sql, params)
            return cur.fetchone() is not None


def schedule_interview(company_id, candidate_id, jd_id, interview_date,
                       interview_time, meeting_type, interviewer_id,
                       interviewer_name, notes=""):
    if check_slot_conflict(company_id, interviewer_id, interview_date, interview_time):
        raise ValueError(
            f"You already have an interview scheduled on {interview_date} at {interview_time}. "
            "Please choose a different time."
        )
    # Fetch candidate details for the calendar event
    _cand = fetch_approved_candidate_by_id(candidate_id, company_id)
    _cand_name  = _cand["candidate_name"]  if _cand else ""
    _cand_email = _cand["candidate_email"] if _cand else ""
    meeting_link = generate_meet_link(
        meeting_type,
        interview_date=str(interview_date),
        interview_time=str(interview_time),
        candidate_name=_cand_name,
        candidate_email=_cand_email,
        company_id=company_id,
    )
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id FROM interviews
                WHERE  company_id   = %s
                  AND  candidate_id = %s
                  AND  status       = 'cancelled'
                ORDER  BY id DESC
                LIMIT  1
            """, (company_id, candidate_id))
            existing = cur.fetchone()

            if existing:
                cur.execute("""
                    UPDATE interviews
                    SET    jd_id            = %s,
                           interview_date   = %s,
                           interview_time   = %s,
                           meeting_type     = %s,
                           interviewer_id   = %s,
                           interviewer_name = %s,
                           notes            = %s,
                           meeting_link     = %s,
                           status           = 'scheduled',
                           email_sent       = FALSE,
                           interview_result = NULL,
                           conducted_at     = NULL
                    WHERE  id = %s
                    RETURNING id
                """, (jd_id, interview_date, interview_time, meeting_type,
                      interviewer_id, interviewer_name, notes, meeting_link,
                      existing[0]))
                interview_id = cur.fetchone()[0]
            else:
                cur.execute("""
                    INSERT INTO interviews
                        (company_id, candidate_id, jd_id, interview_date,
                         interview_time, meeting_type, interviewer_id,
                         interviewer_name, notes, meeting_link)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING id
                """, (company_id, candidate_id, jd_id, interview_date,
                      interview_time, meeting_type, interviewer_id,
                      interviewer_name, notes, meeting_link))
                interview_id = cur.fetchone()[0]
        conn.commit()
    return {"id": interview_id, "meeting_link": meeting_link}


def fetch_interviews(company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT i.id, ac.candidate_name, ac.candidate_email,
                       ac.job_title, i.interview_date, i.interview_time,
                       i.meeting_type, i.status, i.interviewer_name,
                       i.notes, i.email_sent, i.candidate_id, i.meeting_link,
                       i.interview_result
                FROM   interviews i
                JOIN   approved_candidates ac ON ac.id = i.candidate_id
                WHERE  i.company_id = %s
                  AND  i.status    != 'cancelled'
                  -- Hide candidates already moved to onboarding
                  AND  COALESCE(i.interview_result, '') != 'approved'
                ORDER  BY i.interview_date ASC, i.interview_time ASC
            """, (company_id,))
            rows = cur.fetchall()

    today = datetime.date.today()
    result = []
    for r in rows:
        interview_date = r[4]
        status = r[7]
        if status in ("scheduled", "rescheduled"):
            try:
                d = interview_date if isinstance(interview_date, datetime.date) else datetime.date.fromisoformat(str(interview_date))
                if d < today:
                    status = "delayed"
            except Exception:
                pass
        result.append({
            "id": r[0], "candidate_name": r[1], "candidate_email": r[2],
            "job_title": r[3], "interview_date": str(r[4]),
            "interview_time": str(r[5])[:5],
            "meeting_type": r[6], "status": status, "db_status": r[7],
            "interviewer_name": r[8], "notes": r[9],
            "email_sent": r[10], "candidate_id": r[11],
            "meeting_link": r[12], "interview_result": r[13]
        })
    return result


def fetch_todays_interviews(company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT i.id, ac.candidate_name, ac.job_title,
                       i.interview_time, i.meeting_type, i.meeting_link
                FROM   interviews i
                JOIN   approved_candidates ac ON ac.id = i.candidate_id
                WHERE  i.company_id    = %s
                  AND  i.interview_date = CURRENT_DATE
                  AND  i.status NOT IN ('cancelled', 'conducted')
                ORDER  BY i.interview_time ASC
            """, (company_id,))
            rows = cur.fetchall()
    return [{
        "id": r[0], "candidate_name": r[1], "job_title": r[2],
        "interview_time": str(r[3])[:5], "meeting_type": r[4],
        "meeting_link": r[5]
    } for r in rows]


def reschedule_interview(interview_id, company_id, new_date, new_time,
                         new_type, interviewer_id):
    if check_slot_conflict(company_id, interviewer_id, new_date, new_time,
                           exclude_id=interview_id):
        raise ValueError(f"You already have an interview on {new_date} at {new_time}.")

    # Fetch candidate details for the calendar event
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ac.candidate_name, ac.candidate_email, i.candidate_id
                FROM interviews i
                JOIN approved_candidates ac ON ac.id = i.candidate_id
                WHERE i.id = %s AND i.company_id = %s
            """, (interview_id, company_id))
            row = cur.fetchone()
    _cand_name  = row[0] if row else ""
    _cand_email = row[1] if row else ""

    meeting_link = generate_meet_link(
        new_type,
        interview_date=str(new_date),
        interview_time=str(new_time),
        candidate_name=_cand_name,
        candidate_email=_cand_email,
        company_id=company_id,
    )
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE interviews
                SET    interview_date = %s,
                       interview_time = %s,
                       meeting_type   = %s,
                       meeting_link   = %s,
                       status         = 'rescheduled',
                       email_sent     = FALSE
                WHERE  id = %s AND company_id = %s
            """, (new_date, new_time, new_type, meeting_link, interview_id, company_id))
        conn.commit()
    return {"meeting_link": meeting_link}


def cancel_interview(interview_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE interviews SET status = 'cancelled'
                WHERE  id = %s AND company_id = %s
            """, (interview_id, company_id))
        conn.commit()


def mark_interview_conducted(interview_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE interviews
                SET    status = 'conducted',
                       conducted_at = NOW()
                WHERE  id = %s AND company_id = %s
                  AND  status != 'cancelled'
            """, (interview_id, company_id))
        conn.commit()


def set_interview_result(interview_id, company_id, result):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE interviews
                SET    interview_result = %s
                WHERE  id = %s AND company_id = %s AND status = 'conducted'
            """, (result, interview_id, company_id))
        conn.commit()


def fetch_onboarding_candidates(company_id):
    import json as _json
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT ac.id, ac.candidate_name, ac.candidate_email,
                       ac.job_title, ac.final_score, ac.jd_id,
                       ac.approved_at, ac.onboarding_salary,
                       ac.offer_sent, ac.offer_sent_at,
                       i.id AS interview_id, ac.joining_date,
                       COALESCE(ac.onboarding_doc_sent, FALSE) AS onboarding_doc_sent,
                       ac.onboarding_doc_sent_at,
                       jd.form_data
                FROM   approved_candidates ac
                JOIN   interviews i ON i.candidate_id = ac.id
                    AND i.interview_result = 'approved'
                    AND i.status = 'conducted'
                LEFT JOIN JobDescriptions jd ON jd.thread_id = ac.jd_id
                WHERE  ac.company_id = %s
                  AND  ac.onboarding_cancelled IS NOT TRUE
                ORDER  BY ac.approved_at DESC
            """, (company_id,))
            rows = cur.fetchall()

    result = []
    for r in rows:
        # Extract salaryMin from JD form_data as default for onboarding salary field
        jd_salary_min = None
        if r[14]:
            try:
                jd_data = _json.loads(r[14]) if isinstance(r[14], str) else r[14]
                jd_salary_min = jd_data.get("salaryMin") or jd_data.get("salary_min")
            except Exception:
                pass
        result.append({
            "id": r[0], "candidate_name": r[1], "candidate_email": r[2],
            "job_title": r[3], "final_score": float(r[4] or 0),
            "jd_id": r[5], "approved_at": str(r[6]),
            "onboarding_salary": float(r[7]) if r[7] else None,
            "jd_salary_min": float(jd_salary_min) if jd_salary_min else None,
            "offer_sent": bool(r[8]), "offer_sent_at": str(r[9]) if r[9] else None,
            "interview_id": r[10],
            "joining_date": str(r[11]) if r[11] else None,
            "onboarding_doc_sent": bool(r[12]),
            "onboarding_doc_sent_at": str(r[13]) if r[13] else None,
        })
    return result


def update_onboarding_salary(candidate_id, company_id, salary):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE approved_candidates
                SET    onboarding_salary = %s
                WHERE  id = %s AND company_id = %s
            """, (salary, candidate_id, company_id))
        conn.commit()


def update_joining_date(candidate_id, company_id, joining_date):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE approved_candidates
                SET    joining_date = %s
                WHERE  id = %s AND company_id = %s
            """, (joining_date, candidate_id, company_id))
        conn.commit()


def mark_offer_sent(candidate_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE approved_candidates
                SET    offer_sent = TRUE, offer_sent_at = NOW()
                WHERE  id = %s AND company_id = %s
            """, (candidate_id, company_id))
        conn.commit()


def mark_onboarding_doc_sent(candidate_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE approved_candidates
                SET    onboarding_doc_sent = TRUE, onboarding_doc_sent_at = NOW()
                WHERE  id = %s AND company_id = %s
            """, (candidate_id, company_id))
        conn.commit()


def cancel_onboarding(candidate_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE approved_candidates
                SET    onboarding_cancelled = TRUE
                WHERE  id = %s AND company_id = %s
            """, (candidate_id, company_id))
            # Also reset the interview result so they don't show up
            cur.execute("""
                UPDATE interviews
                SET    interview_result = 'cancelled_onboarding'
                WHERE  candidate_id = %s AND company_id = %s
                  AND  interview_result = 'approved'
            """, (candidate_id, company_id))
        conn.commit()


def fetch_jd_salary_range(jd_id, company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT form_data FROM JobDescriptions
                WHERE thread_id = %s AND company_id = %s
            """, (jd_id, company_id))
            row = cur.fetchone()
    if not row:
        return None, None
    import json
    try:
        data = json.loads(row[0]) if isinstance(row[0], str) else row[0]
        salary_min = data.get("salary_min") or data.get("salaryMin") or data.get("salary_from")
        salary_max = data.get("salary_max") or data.get("salaryMax") or data.get("salary_to")
        return salary_min, salary_max
    except Exception:
        return None, None


def mark_email_sent(interview_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE interviews SET email_sent = TRUE WHERE id = %s",
                (interview_id,)
            )
        conn.commit()


def count_summary(company_id):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    COUNT(*) FILTER (WHERE interview_date = CURRENT_DATE
                                      AND status NOT IN ('cancelled','conducted'))        AS today,
                    COUNT(*) FILTER (WHERE interview_date >= CURRENT_DATE
                                      AND interview_date < CURRENT_DATE + 7
                                      AND status NOT IN ('cancelled','conducted'))        AS this_week,
                    COUNT(*) FILTER (WHERE status IN ('scheduled','rescheduled'))         AS pending,
                    COUNT(*) FILTER (WHERE status = 'conducted')                          AS conducted,
                    COUNT(*) FILTER (WHERE interview_date < CURRENT_DATE
                                      AND status IN ('scheduled','rescheduled'))          AS delayed
                FROM interviews
                WHERE company_id = %s
            """, (company_id,))
            row = cur.fetchone()
    return {
        "today": row[0], "this_week": row[1], "pending": row[2],
        "conducted": row[3], "delayed": row[4]
    }