"""
AI Job Monitor — HireGenie
==============================
Runs daily at 09:00 for every company.

Flow:
  1. Fetch all posted JDs + their stats (views, clicks, apps, deadline, skills, salary)
  2. Send ONE GPT-4o call per company with all job data
  3. GPT returns a JSON array  [{title, insight, action, urgency}, ...]
  4. Save results to ai_suggestions table (keyed by jd_id + date)
  5. Email the recruiter a beautiful HTML digest

The monitor page reads today's cached suggestions via /api/ai-suggestions
instead of calling GPT on every page load.
"""

import os
import json
import logging
import datetime

logger = logging.getLogger(__name__)

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")


# ─────────────────────────── GPT call ────────────────────────────────────────

def _call_gpt(jobs_payload: list[dict]) -> list[dict]:
    """Send job stats to GPT-4o and return parsed suggestions array."""
    import urllib.request
    import urllib.error
    import re

    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is not set in .env")

    system_prompt = (
        "You are an expert recruitment analyst for an AI hiring platform called HireGenie. "
        "You will receive a JSON array of active job postings with their engagement stats. "
        "For EACH job, analyse the data and return a specific, actionable suggestion. "
        "Respond ONLY with a valid JSON array — no markdown fences, no preamble, no trailing text. "
        "Each item must have exactly these keys:\n"
        "  - jd_id: string (copy from input)\n"
        "  - title: string (copy from input)\n"
        "  - insight: string (1-2 sentences, specific to the numbers — mention actual stats)\n"
        "  - action: string (1 concrete thing the recruiter can do TODAY)\n"
        "  - urgency: one of 'high', 'medium', 'low'\n\n"
        "Urgency guide:\n"
        "  high   — active job, deadline within 3 days, or 0 applications after 3+ days posted\n"
        "  medium — active job with low engagement or approaching deadline\n"
        "  low    — job is performing well or expired (just informational)\n\n"
        "Be specific: say '8 views but 0 clicks' not 'low engagement'. "
        "If no salary is listed, suggest adding one. "
        "If skills list is short (<3), suggest expanding it. "
        "Keep insight and action concise (max 30 words each) so the full array fits in one response."
    )

    user_prompt = (
        "Analyse these job postings and return suggestions as a JSON array:\n\n"
        + json.dumps(jobs_payload, indent=2)
    )

    # Scale token budget: ~150 tokens per job, minimum 1500, maximum 4000
    max_tokens = min(4000, max(1500, len(jobs_payload) * 150))

    body = json.dumps({
        "model": "gpt-4o",
        "temperature": 0.4,
        "max_tokens": max_tokens,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.openai.com/v1/chat/completions",
        data=body,
        headers={
            "Content-Type":  "application/json",
            "Authorization": f"Bearer {OPENAI_API_KEY}",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"OpenAI API error {e.code}: {e.read().decode()}") from e

    raw_text = data["choices"][0]["message"]["content"].strip()

    # Log finish reason so truncation is visible in server logs
    finish_reason = data["choices"][0].get("finish_reason", "unknown")
    if finish_reason == "length":
        logger.warning(
            f"[AIMonitor] GPT response was truncated (finish_reason=length). "
            f"max_tokens={max_tokens}, jobs={len(jobs_payload)}. "
            "Will attempt to salvage partial JSON."
        )

    # Strip markdown fences if GPT wraps in ```json ... ```
    if raw_text.startswith("```"):
        raw_text = raw_text.split("```")[1]
        if raw_text.startswith("json"):
            raw_text = raw_text[4:]
    raw_text = raw_text.strip()

    # Try parsing the full response first
    try:
        return json.loads(raw_text)
    except json.JSONDecodeError:
        pass

    # Salvage partial array: extract every complete {...} object in the array
    # This handles truncation mid-array gracefully.
    logger.warning("[AIMonitor] Full JSON parse failed — attempting partial recovery.")
    objects = []
    depth = 0
    start = None
    for i, ch in enumerate(raw_text):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0 and start is not None:
                fragment = raw_text[start:i + 1]
                try:
                    obj = json.loads(fragment)
                    # Only keep items that have the required keys
                    if {"jd_id", "insight", "action", "urgency"}.issubset(obj.keys()):
                        objects.append(obj)
                except json.JSONDecodeError:
                    pass
                start = None

    if objects:
        logger.info(f"[AIMonitor] Recovered {len(objects)} suggestion(s) from partial response.")
        return objects

    raise ValueError(
        f"Could not parse GPT response as JSON (finish_reason={finish_reason}). "
        f"First 200 chars: {raw_text[:200]}"
    )


# ─────────────────────────── DB helpers ──────────────────────────────────────

def _fetch_active_jobs_with_stats(company_id: int) -> list[dict]:
    """Pull every posted JD + analytics + application count for a company."""
    from app.services.db_service import get_db_connection
    from app.extensions import mongo_client
    import os as _os

    mongo_db         = mongo_client[_os.getenv("MONGO_DB_NAME", "resume_cache")]
    mongo_collection = mongo_db["candidates"]

    today = datetime.date.today().isoformat()

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT jd.thread_id, jd.title, jd.form_data, jd.created_at,
                       COALESCE(ja.views, 0)  AS views,
                       COALESCE(ja.clicks, 0) AS clicks
                FROM   JobDescriptions jd
                LEFT JOIN jd_analytics ja ON ja.thread_id = jd.thread_id
                                          AND ja.company_id = jd.company_id
                WHERE  jd.company_id = %s AND jd.posted = TRUE
                ORDER  BY jd.created_at DESC
                """,
                (company_id,),
            )
            rows = cur.fetchall()

    jobs = []
    for thread_id, title, form_data, created_at, views, clicks in rows:
        fd = form_data if isinstance(form_data, dict) else json.loads(form_data or "{}")
        deadline     = fd.get("deadline", "")
        # Salary can be stored as a freeform string ("50K-90K", "80000", etc.)
        # or as separate salaryMin / salaryMax keys — normalise to one display string.
        def _parse_salary(fd):
            raw = fd.get("salary") or ""
            if raw and str(raw).strip():
                return str(raw).strip()
            lo = fd.get("salaryMin") or fd.get("salary_min") or ""
            hi = fd.get("salaryMax") or fd.get("salary_max") or ""
            if lo and hi:
                return f"{lo}-{hi}"
            return lo or hi or None

        salary = _parse_salary(fd)
        skills       = fd.get("skills", [])

        is_active    = not deadline or deadline >= today
        days_posted  = (datetime.date.today() - created_at.date()).days if created_at else 0
        app_count    = mongo_collection.count_documents({
            "jd_id":      thread_id,
            "company_id": company_id,
        })

        jobs.append({
            "jd_id":       thread_id,
            "title":       title,
            "is_active":   is_active,
            "views":       views,
            "clicks":      clicks,
            "applications": app_count,
            "days_posted": days_posted,
            "deadline":    deadline,
            "salary":      salary,  # e.g. "50K-90K" or None if not listed
            "skills":      skills if isinstance(skills, list) else [],
        })

    return jobs


def _save_suggestions(company_id: int, suggestions: list[dict]) -> None:
    """Upsert GPT suggestions into the ai_suggestions table for today."""
    from app.services.db_service import get_db_connection

    today = datetime.date.today().isoformat()

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            for s in suggestions:
                cur.execute(
                    """
                    INSERT INTO ai_suggestions
                        (jd_id, company_id, suggestion_date, insight, action, urgency, generated_at)
                    VALUES (%s, %s, %s, %s, %s, %s, NOW())
                    ON CONFLICT (jd_id, suggestion_date)
                    DO UPDATE SET
                        insight      = EXCLUDED.insight,
                        action       = EXCLUDED.action,
                        urgency      = EXCLUDED.urgency,
                        generated_at = NOW()
                    """,
                    (
                        s.get("jd_id", ""),
                        company_id,
                        today,
                        s.get("insight", ""),
                        s.get("action",  ""),
                        s.get("urgency", "medium"),
                    ),
                )
        conn.commit()


def _load_today_suggestions(company_id: int) -> list[dict]:
    """Read today's cached suggestions from ai_suggestions table."""
    from app.services.db_service import get_db_connection

    today = datetime.date.today().isoformat()

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT s.jd_id, jd.title, s.insight, s.action, s.urgency, s.generated_at,
                       COALESCE(ja.views, 0), COALESCE(ja.clicks, 0)
                FROM   ai_suggestions s
                JOIN   JobDescriptions jd ON jd.thread_id = s.jd_id
                LEFT JOIN jd_analytics ja ON ja.thread_id = s.jd_id AND ja.company_id = s.company_id
                WHERE  s.company_id = %s AND s.suggestion_date = %s
                ORDER  BY
                    CASE s.urgency WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END
                """,
                (company_id, today),
            )
            rows = cur.fetchall()

    return [
        {
            "jd_id":        r[0],
            "title":        r[1],
            "insight":      r[2],
            "action":       r[3],
            "urgency":      r[4],
            "generated_at": r[5].strftime("%H:%M") if r[5] else "",
            "views":        r[6],
            "clicks":       r[7],
        }
        for r in rows
    ]


# ─────────────────────────── Email ───────────────────────────────────────────

def _build_digest_html(company_name: str, suggestions: list[dict],
                       jobs: list[dict], today_str: str) -> str:
    urgency_cfg = {
        "high":   ("#fef2f2", "#fca5a5", "#7f1d1d", "#dc2626", "🔴 Needs Attention"),
        "medium": ("#fffbeb", "#fde68a", "#78350f", "#d97706", "🟡 Review Soon"),
        "low":    ("#f0fdf4", "#bbf7d0", "#14532d", "#16a34a", "🟢 Looking Good"),
    }

    cards_html = ""
    for s in suggestions:
        bg, border, text, accent, label = urgency_cfg.get(
            s["urgency"], urgency_cfg["medium"]
        )
        cards_html += f"""
      <div style="border:1px solid {border};border-radius:12px;
                  background:{bg};padding:20px 24px;margin-bottom:16px;">
        <div style="display:flex;justify-content:space-between;align-items:center;
                    margin-bottom:8px;flex-wrap:wrap;gap:8px;">
          <strong style="font-size:15px;color:#1f2937;">{s['title']}</strong>
          <span style="font-size:12px;font-weight:700;color:{accent};
                       background:white;border:1px solid {border};
                       padding:3px 10px;border-radius:99px;">{label}</span>
        </div>
        <p style="margin:0 0 8px;font-size:14px;color:#374151;line-height:1.6;">
          <strong>📊 Insight:</strong> {s['insight']}
        </p>
        <div style="background:white;border-left:3px solid {accent};
                    border-radius:0 8px 8px 0;padding:10px 14px;margin-top:6px;">
          <p style="margin:0;font-size:13px;color:#4b5563;line-height:1.5;">
            <strong>✅ Action:</strong> {s['action']}
          </p>
        </div>
        <p style="margin:10px 0 0;font-size:11px;color:#9ca3af;">
          Views: {s.get('views',0)} · Clicks: {s.get('clicks',0)} · Generated at {s.get('generated_at','')}
        </p>
      </div>"""

    high_count   = sum(1 for s in suggestions if s["urgency"] == "high")
    active_count = sum(1 for j in jobs if j["is_active"])

    return f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:'Segoe UI',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:32px 0;">
  <tr><td align="center">
    <table width="620" cellpadding="0" cellspacing="0"
           style="background:#fff;border-radius:16px;overflow:hidden;
                  box-shadow:0 4px 24px rgba(0,0,0,0.08);">

      <!-- Header -->
      <tr>
        <td style="background:linear-gradient(135deg,#4f46e5 0%,#7c3aed 100%);
                   padding:36px 40px;text-align:center;">
          <h1 style="margin:0;color:#fff;font-size:26px;font-weight:700;">🧞 HireGenie</h1>
          <p style="margin:8px 0 0;color:#c7d2fe;font-size:14px;">
            Daily Job Monitoring Report · {today_str}
          </p>
        </td>
      </tr>

      <!-- Summary stats -->
      <tr>
        <td style="padding:28px 40px 0;">
          <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
              <td width="30%" style="text-align:center;padding:16px;
                  background:#f5f3ff;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#4f46e5;">
                  {len(jobs)}
                </p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;
                    text-transform:uppercase;letter-spacing:.5px;">Total Posts</p>
              </td>
              <td width="5%"></td>
              <td width="30%" style="text-align:center;padding:16px;
                  background:#f0fdf4;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#16a34a;">
                  {active_count}
                </p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;
                    text-transform:uppercase;letter-spacing:.5px;">Active</p>
              </td>
              <td width="5%"></td>
              <td width="30%" style="text-align:center;padding:16px;
                  background:#fef2f2;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#dc2626;">
                  {high_count}
                </p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;
                    text-transform:uppercase;letter-spacing:.5px;">Need Attention</p>
              </td>
            </tr>
          </table>
        </td>
      </tr>

      <!-- AI Suggestions -->
      <tr>
        <td style="padding:28px 40px 0;">
          <h2 style="margin:0 0 16px;font-size:16px;font-weight:700;color:#1f2937;
                     border-left:4px solid #4f46e5;padding-left:12px;">
            🤖 GPT-Powered Suggestions
          </h2>
          {cards_html if cards_html else
           '<p style="color:#6b7280;font-size:14px;">All postings are performing well — no urgent actions needed today.</p>'}
        </td>
      </tr>

      <!-- CTA -->
      <tr>
        <td style="padding:24px 40px;">
          <div style="background:linear-gradient(135deg,#ede9fe,#fae8ff);
                      border-radius:12px;padding:20px 24px;text-align:center;">
            <p style="margin:0 0 4px;font-size:14px;font-weight:700;color:#4f46e5;">
              Ready to take action?
            </p>
            <p style="margin:0;font-size:13px;color:#6b7280;">
              Log in to your portal to review and improve your job postings.
            </p>
          </div>
        </td>
      </tr>

      <!-- Footer -->
      <tr>
        <td style="background:#f9fafb;padding:20px 40px;text-align:center;
                   border-top:1px solid #e5e7eb;">
          <p style="margin:0;font-size:11px;color:#9ca3af;">
            © HireGenie · AI Recruitment Portal ·
            This report is auto-generated daily at 09:00 by GPT-4o.
          </p>
        </td>
      </tr>

    </table>
  </td></tr>
</table>
</body>
</html>"""


def _send_digest_email(to_email: str, company_name: str,
                       suggestions: list[dict], jobs: list[dict]) -> None:
    from app.services.email_service import _build_email, _send

    today_str = datetime.date.today().strftime("%B %d, %Y")
    high_count = sum(1 for s in suggestions if s["urgency"] == "high")
    subject_flag = " 🔴" if high_count > 0 else " ✅"

    plain = (
        f"HireGenie Daily Monitoring Report – {today_str}\n\n"
        f"Company: {company_name}\n"
        f"Active Jobs: {sum(1 for j in jobs if j['is_active'])}\n"
        f"Jobs Needing Attention: {high_count}\n\n"
        "GPT Suggestions:\n"
        + "\n".join(
            f"[{s['urgency'].upper()}] {s['title']}\n"
            f"  Insight: {s['insight']}\n"
            f"  Action: {s['action']}\n"
            for s in suggestions
        )
        + "\nLog in to HireGenie to take action."
    )

    html = _build_digest_html(company_name, suggestions, jobs, today_str)

    _send(_build_email(
        from_email=os.environ.get("MAIL_FROM_EMAIL", ""),
        from_name=os.environ.get("MAIL_FROM_NAME", "HireGenie"),
        to_email=to_email,
        to_name=company_name,
        subject=f"📊 Daily Job Report – {today_str}{subject_flag} | {company_name}",
        plain=plain,
        html=html,
    ))


# ─────────────────────────── Main entry point ─────────────────────────────────

def run_ai_monitor_for_company(company_id: int) -> None:
    """
    Full pipeline for one company:
      fetch jobs → call GPT → save to DB → send email
    Called by the scheduler (inside Flask app context).
    """
    from app.services.db_service import get_db_connection

    # Get company email
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT name, email FROM companies WHERE id = %s", (company_id,))
            row = cur.fetchone()
    if not row:
        logger.warning(f"[AIMonitor] company_id={company_id} not found, skipping.")
        return

    company_name, company_email = row
    if not company_email:
        logger.warning(f"[AIMonitor] company_id={company_id} has no email, skipping.")
        return

    # 1. Fetch jobs
    jobs = _fetch_active_jobs_with_stats(company_id)
    if not jobs:
        logger.info(f"[AIMonitor] No posted jobs for company_id={company_id}, skipping.")
        return

    logger.info(f"[AIMonitor] {company_name}: {len(jobs)} jobs found, calling GPT…")

    # 2. Call GPT
    try:
        suggestions = _call_gpt(jobs)
    except Exception as e:
        logger.error(f"[AIMonitor] GPT call failed for company_id={company_id}: {e}")
        return

    if not suggestions:
        logger.warning(f"[AIMonitor] GPT returned empty suggestions for company_id={company_id}")
        return

    # 3. Save to DB
    try:
        _save_suggestions(company_id, suggestions)
        logger.info(f"[AIMonitor] Saved {len(suggestions)} suggestions for {company_name}")
    except Exception as e:
        logger.error(f"[AIMonitor] DB save failed for company_id={company_id}: {e}")
        return

    # 4. Enrich suggestions with views/clicks from jobs dict for email
    jobs_by_id = {j["jd_id"]: j for j in jobs}
    for s in suggestions:
        job = jobs_by_id.get(s.get("jd_id", ""), {})
        s["views"]  = job.get("views",  0)
        s["clicks"] = job.get("clicks", 0)
        s.setdefault("generated_at", datetime.datetime.now().strftime("%H:%M"))

    # Sort by urgency
    order = {"high": 0, "medium": 1, "low": 2}
    suggestions.sort(key=lambda x: order.get(x.get("urgency", "low"), 1))

    # 5. Send email
    try:
        _send_digest_email(company_email, company_name, suggestions, jobs)
        logger.info(f"[AIMonitor] Digest sent to {company_email}")
    except Exception as e:
        logger.error(f"[AIMonitor] Email failed for company_id={company_id}: {e}")


def get_today_suggestions_for_company(company_id: int) -> list[dict]:
    """
    Used by the /api/ai-suggestions route.
    Returns cached suggestions for today — never calls GPT.
    """
    try:
        return _load_today_suggestions(company_id)
    except Exception as e:
        logger.error(f"[AIMonitor] Failed to load suggestions for company_id={company_id}: {e}")
        return []