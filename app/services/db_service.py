import psycopg2
from flask import current_app
import os

def get_db_connection():
    cfg = current_app.config
    # return psycopg2.connect(
    #     host=cfg["POSTGRES_HOST"],
    #     database=cfg["POSTGRES_DB"],
    #     user=cfg["POSTGRES_USER"],
    #     password=cfg["POSTGRES_PASS"],
    #     sslmode="require",
    #     channel_binding="require",
    # )
    return psycopg2.connect(
        os.getenv("POSTGRE_URL"),
        sslmode="require"
    )

def fetch_all_jds(company_id: int) -> list[dict]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT thread_id, title, posted
                FROM   JobDescriptions
                WHERE  company_id = %s
                ORDER  BY created_at DESC
                """,
                (company_id,),
            )
            rows = cur.fetchall()
    return [{"thread_id": tid, "title": title, "posted": posted}
            for tid, title, posted in rows]


def fetch_jd_by_thread(thread_id: str, company_id: int):
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT form_data, posted
                FROM   JobDescriptions
                WHERE  thread_id = %s AND company_id = %s
                """,
                (thread_id, company_id),
            )
            return cur.fetchone()


def upsert_jd(thread_id: str, title: str, form_json: str, company_id: int) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # ON CONFLICT only updates if the existing row belongs to the SAME company.
            # This prevents one company from accidentally overwriting another company's JD
            # if a thread_id collision ever occurs (extremely unlikely with uuid4 but safe).
            cur.execute(
                """
                INSERT INTO JobDescriptions
                    (thread_id, title, form_data, company_id, created_at, updated_at)
                VALUES (%s, %s, %s, %s, NOW(), NOW())
                ON CONFLICT (thread_id) DO UPDATE SET
                    form_data  = EXCLUDED.form_data,
                    title      = EXCLUDED.title,
                    updated_at = NOW()
                WHERE JobDescriptions.company_id = EXCLUDED.company_id
                """,
                (thread_id, title, form_json, company_id),
            )
        conn.commit()


def delete_jd(thread_id: str, company_id: int) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM JobDescriptions WHERE thread_id = %s AND company_id = %s",
                (thread_id, company_id),
            )
        conn.commit()


def mark_jd_as_posted(thread_id: str, company_id: int) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE JobDescriptions
                SET    posted = TRUE
                WHERE  thread_id = %s AND company_id = %s
                """,
                (thread_id, company_id),
            )
        conn.commit()


def fetch_posted_jds(company_id: int) -> list[tuple]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT thread_id, title, form_data
                FROM   JobDescriptions
                WHERE  posted = TRUE AND company_id = %s
                """,
                (company_id,),
            )
            return cur.fetchall()

# fetch dashboard stats from db
def fetch_dashboard_stats(company_id: int) -> dict:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # Active (posted) job descriptions
            cur.execute(
                "SELECT COUNT(*) FROM JobDescriptions WHERE company_id = %s AND posted = TRUE",
                (company_id,),
            )
            active_jobs = cur.fetchone()[0]

            cur.execute(
                """
                SELECT COUNT(*)
                FROM   interviews
                WHERE  company_id    = %s
                  AND  interview_date = CURRENT_DATE
                  AND  status        != 'cancelled'
                """,
                (company_id,),
            )
            interviews_today = cur.fetchone()[0]

            cur.execute(
                """
                SELECT COUNT(*)
                FROM   approved_candidates
                WHERE  company_id  = %s
                  AND  approved_at >= DATE_TRUNC('month', CURRENT_DATE)
                """,
                (company_id,),
            )
            approved_this_month = cur.fetchone()[0]

            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status = 'scheduled')   AS scheduled,
                    COUNT(*) FILTER (WHERE status = 'rescheduled')   AS rescheduled,
                    COUNT(*) FILTER (WHERE status = 'conducted')   AS completed
                FROM interviews
                WHERE company_id = %s
                """,
                (company_id,),
            )
            interview_row = cur.fetchone()
            interviews_scheduled = (interview_row[0] + interview_row[1])  or 0
            interviews_completed = interview_row[2] or 0

            cur.execute(
                "SELECT COUNT(*) FROM approved_candidates WHERE company_id = %s",
                (company_id,),
            )
            total_approved = cur.fetchone()[0]

            cur.execute(
                """
                SELECT
                    ac.candidate_name,
                    ac.job_title,
                    ac.approved_at,
                    COALESCE(i.status, 'approved') AS latest_status
                FROM   approved_candidates ac
                LEFT JOIN LATERAL (
                    SELECT status
                    FROM   interviews
                    WHERE  candidate_id = ac.id
                      AND  status      != 'cancelled'
                    ORDER  BY created_at DESC
                    LIMIT  1
                ) i ON TRUE
                WHERE  ac.company_id = %s
                ORDER  BY ac.approved_at DESC
                LIMIT  6
                """,
                (company_id,),
            )
            recent_rows = cur.fetchall()

    recent_activity = []
    for row in recent_rows:
        name, role, approved_at, status = row
        status_map = {
            "scheduled":  "Interview Scheduled",
            "completed":  "Interview Completed",
            "approved":   "Resume Approved",
            "rescheduled": "Interview Rescheduled",
        }
        label = status_map.get(status, status.replace("_", " ").title())

        from datetime import datetime, timezone
        now = datetime.now(timezone.utc)
        if approved_at.tzinfo is None:
            approved_at = approved_at.replace(tzinfo=timezone.utc)
        diff = now - approved_at
        hours = int(diff.total_seconds() // 3600)
        if hours < 1:
            time_label = "Just now"
        elif hours < 24:
            time_label = f"{hours} hour{'s' if hours > 1 else ''} ago"
        else:
            days = hours // 24
            time_label = f"{days} day{'s' if days > 1 else ''} ago"

        parts = name.strip().split()
        initials = (parts[0][0] + parts[-1][0]).upper() if len(parts) >= 2 else name[:2].upper()

        recent_activity.append({
            "initials": initials,
            "name": name,
            "role": role or "—",
            "status": label,
            "time": time_label,
        })

    return {
        "active_jobs": active_jobs,
        "interviews_today": interviews_today,
        "approved_this_month": approved_this_month,
        "total_approved": total_approved,
        "interviews_scheduled": interviews_scheduled,
        "interviews_completed": interviews_completed,
        "recent_activity": recent_activity,
    }


def save_linkedin_credentials(company_id: int, token: str, urn: str) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE companies SET linkedin_token = %s, linkedin_urn = %s WHERE id = %s",
                (token, urn, company_id),
            )
        conn.commit()


def get_linkedin_credentials(company_id: int):
    """Returns (token, urn) or (None, None)."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT linkedin_token, linkedin_urn FROM companies WHERE id = %s",
                (company_id,),
            )
            row = cur.fetchone()
            return (row[0], row[1]) if row else (None, None)


# ─────────────────────────────────────────────────────────────────────────────
# GOOGLE OAUTH TOKEN  (stored as JSON text in companies.google_token_json)
# Run once in your DB:
#   ALTER TABLE companies ADD COLUMN IF NOT EXISTS google_token_json TEXT;
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# ONBOARDING TEMPLATE  (B2 key + original filename stored in companies table)
# Run once in your DB:
#   ALTER TABLE companies ADD COLUMN IF NOT EXISTS onboarding_template_key TEXT;
#   ALTER TABLE companies ADD COLUMN IF NOT EXISTS onboarding_template_name TEXT;
# ─────────────────────────────────────────────────────────────────────────────

def save_onboarding_template_key(company_id: int, b2_key: str, filename: str) -> None:
    """Store the B2 object key and original filename for this company's onboarding template."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE companies SET onboarding_template_key = %s, onboarding_template_name = %s WHERE id = %s",
                (b2_key, filename, company_id),
            )
        conn.commit()


def get_onboarding_template_key(company_id: int):
    """Return (b2_key, filename) or (None, None) if no template uploaded."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT onboarding_template_key, onboarding_template_name FROM companies WHERE id = %s",
                (company_id,),
            )
            row = cur.fetchone()
            return (row[0], row[1]) if row else (None, None)


def clear_onboarding_template_key(company_id: int) -> None:
    """Remove the stored B2 key (after deleting the file from B2)."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE companies SET onboarding_template_key = NULL, onboarding_template_name = NULL WHERE id = %s",
                (company_id,),
            )
        conn.commit()


def save_google_token(company_id: int, token_json: str) -> None:
    """Persist the Google OAuth token JSON string for a company."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE companies SET google_token_json = %s WHERE id = %s",
                (token_json, company_id),
            )
        conn.commit()


def get_google_token(company_id: int) -> str | None:
    """Return the stored Google OAuth token JSON string, or None."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT google_token_json FROM companies WHERE id = %s",
                (company_id,),
            )
            row = cur.fetchone()
            return row[0] if row else None

# ─────────────────────────────────────────────────────────────────────────────
# JD ANALYTICS & MONITORING
# ─────────────────────────────────────────────────────────────────────────────

def increment_jd_view(thread_id: str, company_id: int) -> None:
    """Increment the view counter for a JD (called when apply page is loaded)."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO jd_analytics (thread_id, company_id, views, clicks, updated_at)
                VALUES (%s, %s, 1, 0, NOW())
                ON CONFLICT (thread_id) DO UPDATE SET
                    views      = jd_analytics.views + 1,
                    updated_at = NOW()
                """,
                (thread_id, company_id),
            )
        conn.commit()


def increment_jd_click(thread_id: str, company_id: int) -> None:
    """Increment click counter (called when user clicks Apply Now)."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO jd_analytics (thread_id, company_id, views, clicks, updated_at)
                VALUES (%s, %s, 0, 1, NOW())
                ON CONFLICT (thread_id) DO UPDATE SET
                    clicks     = jd_analytics.clicks + 1,
                    updated_at = NOW()
                """,
                (thread_id, company_id),
            )
        conn.commit()


def fetch_jd_analytics(company_id: int) -> list[dict]:
    """Return analytics (views, clicks, applications) for all posted JDs."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    jd.thread_id,
                    jd.title,
                    jd.form_data,
                    jd.created_at,
                    COALESCE(a.views,  0) AS views,
                    COALESCE(a.clicks, 0) AS clicks
                FROM JobDescriptions jd
                LEFT JOIN jd_analytics a ON a.thread_id = jd.thread_id
                WHERE jd.posted = TRUE AND jd.company_id = %s
                ORDER BY jd.created_at DESC
                """,
                (company_id,),
            )
            return cur.fetchall()


def fetch_weekly_report_data(company_id: int) -> dict:
    """Gather all data needed for the weekly report."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # New applications this week
            cur.execute(
                """
                SELECT COUNT(*) FROM approved_candidates
                WHERE company_id = %s
                  AND approved_at >= DATE_TRUNC('week', CURRENT_DATE)
                """,
                (company_id,),
            )
            new_approvals_week = cur.fetchone()[0]

            # Total active jobs
            cur.execute(
                "SELECT COUNT(*) FROM JobDescriptions WHERE company_id = %s AND posted = TRUE",
                (company_id,),
            )
            active_jobs = cur.fetchone()[0]

            # Interviews this week
            cur.execute(
                """
                SELECT
                    COUNT(*) FILTER (WHERE status IN ('scheduled','rescheduled')) AS scheduled,
                    COUNT(*) FILTER (WHERE status = 'conducted')                  AS conducted
                FROM interviews
                WHERE company_id = %s
                  AND created_at >= DATE_TRUNC('week', CURRENT_DATE)
                """,
                (company_id,),
            )
            irow = cur.fetchone()
            interviews_scheduled = irow[0] or 0
            interviews_conducted = irow[1] or 0

            # Top performing JD this week (by applications)
            cur.execute(
                """
                SELECT jd.title, COUNT(ac.id) AS cnt
                FROM approved_candidates ac
                JOIN JobDescriptions jd ON jd.thread_id = ac.jd_id
                WHERE ac.company_id = %s
                  AND ac.approved_at >= DATE_TRUNC('week', CURRENT_DATE)
                GROUP BY jd.title
                ORDER BY cnt DESC
                LIMIT 1
                """,
                (company_id,),
            )
            top_row = cur.fetchone()
            top_jd = top_row[0] if top_row else None
            top_jd_apps = top_row[1] if top_row else 0

            # JDs with < 3 applications and deadline passed
            cur.execute(
                """
                SELECT jd.thread_id, jd.title, jd.form_data,
                       COUNT(ac.id) AS app_count
                FROM JobDescriptions jd
                LEFT JOIN approved_candidates ac ON ac.jd_id = jd.thread_id AND ac.company_id = jd.company_id
                WHERE jd.company_id = %s AND jd.posted = TRUE
                GROUP BY jd.thread_id, jd.title, jd.form_data
                HAVING COUNT(ac.id) < 3
                """,
                (company_id,),
            )
            low_app_jds = cur.fetchall()

            # Company name & email
            cur.execute(
                "SELECT name, email FROM companies WHERE id = %s",
                (company_id,),
            )
            comp_row = cur.fetchone()
            company_name  = comp_row[0] if comp_row else "Your Company"
            company_email = comp_row[1] if comp_row else None

    return {
        "company_name":        company_name,
        "company_email":       company_email,
        "new_approvals_week":  new_approvals_week,
        "active_jobs":         active_jobs,
        "interviews_scheduled": interviews_scheduled,
        "interviews_conducted":  interviews_conducted,
        "top_jd":              top_jd,
        "top_jd_apps":         top_jd_apps,
        "low_app_jds":         low_app_jds,
    }


def get_all_company_ids() -> list[int]:
    """Return all company IDs for scheduled tasks."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id FROM companies")
            return [row[0] for row in cur.fetchall()]


def save_report_sent(company_id: int) -> None:
    """Record that a weekly report was sent."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO weekly_report_log (company_id, sent_at)
                VALUES (%s, NOW())
                """,
                (company_id,),
            )
        conn.commit()