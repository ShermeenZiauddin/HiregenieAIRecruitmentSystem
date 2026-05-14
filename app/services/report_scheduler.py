"""
Weekly report scheduler for HireGenie.

Usage (add to app startup or run as a separate process):
    from app.services.report_scheduler import start_weekly_report_scheduler
    start_weekly_report_scheduler(app)

The scheduler fires every Monday at 08:00 (server local time).
You can also trigger it manually via:
    POST /api/admin/send-weekly-reports  (login required)
"""

import threading
import time
import datetime
import logging

logger = logging.getLogger(__name__)


def _send_all_reports(app):
    """Send weekly reports to every company.  Must be called inside app context."""
    from app.services.db_service import get_all_company_ids, fetch_weekly_report_data, save_report_sent
    from app.services.email_service import send_weekly_report_email

    with app.app_context():
        company_ids = get_all_company_ids()
        logger.info(f"[WeeklyReport] Sending to {len(company_ids)} companies…")
        for cid in company_ids:
            try:
                data  = fetch_weekly_report_data(cid)
                email = data.get("company_email")
                if not email:
                    logger.warning(f"[WeeklyReport] company_id={cid} has no email, skipping.")
                    continue
                send_weekly_report_email(email, data)
                save_report_sent(cid)
                logger.info(f"[WeeklyReport] Sent to {email} (company_id={cid})")
            except Exception as e:
                logger.error(f"[WeeklyReport] Failed for company_id={cid}: {e}")


def _scheduler_loop(app):
    """Background thread: fires every Monday at 08:00."""
    while True:
        now  = datetime.datetime.now()
        # Next Monday 08:00
        days_until_monday = (7 - now.weekday()) % 7 or 7
        next_run = now.replace(hour=8, minute=0, second=0, microsecond=0) + \
                   datetime.timedelta(days=days_until_monday)
        wait_seconds = (next_run - now).total_seconds()
        logger.info(f"[WeeklyReport] Next run at {next_run} (in {wait_seconds/3600:.1f}h)")
        time.sleep(wait_seconds)
        _send_all_reports(app)


def start_weekly_report_scheduler(app):
    """Start the background scheduler thread (call once at app startup)."""
    t = threading.Thread(target=_scheduler_loop, args=(app,), daemon=True)
    t.start()
    logger.info("[WeeklyReport] Scheduler started (fires every Monday 08:00).")


# ─────────────────────────────────────────────────────────────────────────────
# DAILY AI JOB MONITOR — fires every day at 09:00
# ─────────────────────────────────────────────────────────────────────────────

def _run_all_ai_monitors(app):
    """Run the GPT-powered job monitor for every company (inside app context)."""
    from app.services.db_service import get_all_company_ids
    from app.services.ai_monitor import run_ai_monitor_for_company

    with app.app_context():
        company_ids = get_all_company_ids()
        logger.info(f"[AIMonitor] Running for {len(company_ids)} companies…")
        for cid in company_ids:
            try:
                run_ai_monitor_for_company(cid)
            except Exception as e:
                logger.error(f"[AIMonitor] Unhandled error for company_id={cid}: {e}")


def _ai_monitor_loop(app):
    """Background thread: fires every day at 09:00."""
    while True:
        now = datetime.datetime.now()
        next_run = now.replace(hour=9, minute=0, second=0, microsecond=0)
        if next_run <= now:
            next_run += datetime.timedelta(days=1)
        wait_seconds = (next_run - now).total_seconds()
        logger.info(
            f"[AIMonitor] Next run at {next_run.strftime('%Y-%m-%d %H:%M')} "
            f"(in {wait_seconds / 3600:.1f}h)"
        )
        time.sleep(wait_seconds)
        _run_all_ai_monitors(app)


def start_ai_monitor_scheduler(app):
    """Start the daily AI monitor thread (call once at app startup)."""
    t = threading.Thread(target=_ai_monitor_loop, args=(app,), daemon=True)
    t.start()
    logger.info("[AIMonitor] Scheduler started (fires every day at 09:00).")
