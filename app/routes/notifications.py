"""
Notification routes — in-app bell notifications + user preference toggles.

Tables must be created manually before use. Run this SQL in your editor:

    CREATE TABLE IF NOT EXISTS notifications (
        id          SERIAL PRIMARY KEY,
        company_id  INTEGER NOT NULL,
        user_id     INTEGER,
        type        VARCHAR(60) NOT NULL,
        title       VARCHAR(200) NOT NULL,
        message     TEXT,
        is_read     BOOLEAN DEFAULT FALSE,
        created_at  TIMESTAMPTZ DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS notification_prefs (
        user_id              INTEGER PRIMARY KEY,
        notif_applications   BOOLEAN DEFAULT TRUE,
        notif_reminders      BOOLEAN DEFAULT TRUE,
        notif_reports        BOOLEAN DEFAULT FALSE,
        notif_job_posts      BOOLEAN DEFAULT TRUE,
        notif_activity       BOOLEAN DEFAULT TRUE
    );
"""
from datetime import datetime, timezone
from flask import Blueprint, jsonify, session, request
from app.services.auth_service import login_required
from app.services.db_service import get_db_connection

notifications_bp = Blueprint("notifications", __name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def create_notification(company_id: int, type_: str, title: str,
                         message: str = "", user_id: int = None):
    """Insert a notification row. Call this from other routes/services."""
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO notifications (company_id, user_id, type, title, message)
                       VALUES (%s, %s, %s, %s, %s)""",
                    (company_id, user_id, type_, title, message),
                )
            conn.commit()
    except Exception as e:
        print("create_notification error:", e)


# ── API endpoints ─────────────────────────────────────────────────────────────

@notifications_bp.route("/api/notifications", methods=["GET"])
@login_required
def get_notifications():
    try:
        company_id = session["company_id"]
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT id, type, title, message, is_read, created_at
                       FROM notifications
                       WHERE company_id = %s
                       ORDER BY created_at DESC
                       LIMIT 30""",
                    (company_id,),
                )
                rows = cur.fetchall()

        notifs = [
            {
                "id":         r[0],
                "type":       r[1],
                "title":      r[2],
                "message":    r[3] or "",
                "is_read":    r[4],
                "created_at": r[5].isoformat() if r[5] else "",
            }
            for r in rows
        ]
        unread = sum(1 for n in notifs if not n["is_read"])
        return jsonify({"notifications": notifs, "unread": unread})
    except Exception as e:
        print("get_notifications error:", e)
        return jsonify({"notifications": [], "unread": 0})


@notifications_bp.route("/api/notifications/read-all", methods=["POST"])
@login_required
def mark_all_read():
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE notifications SET is_read = TRUE WHERE company_id = %s",
                    (session["company_id"],),
                )
            conn.commit()
        return jsonify({"message": "All marked as read."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@notifications_bp.route("/api/notifications/read/<int:notif_id>", methods=["POST"])
@login_required
def mark_one_read(notif_id):
    try:
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE notifications SET is_read = TRUE WHERE id = %s AND company_id = %s",
                    (notif_id, session["company_id"]),
                )
            conn.commit()
        return jsonify({"message": "Marked as read."})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@notifications_bp.route("/api/notification-prefs", methods=["GET"])
@login_required
def get_prefs():
    defaults = {
        "notif_applications": True,
        "notif_reminders":    True,
        "notif_reports":      False,
        "notif_job_posts":    True,
        "notif_activity":     True,
    }
    try:
        user_id = session["user_id"]
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """SELECT notif_applications, notif_reminders, notif_reports,
                              notif_job_posts, notif_activity
                       FROM notification_prefs WHERE user_id = %s""",
                    (user_id,),
                )
                row = cur.fetchone()

        if row:
            prefs = {
                "notif_applications": row[0],
                "notif_reminders":    row[1],
                "notif_reports":      row[2],
                "notif_job_posts":    row[3],
                "notif_activity":     row[4],
            }
        else:
            prefs = defaults
        return jsonify(prefs)
    except Exception as e:
        print("get_prefs error:", e)
        # Return defaults with 200 so toggles still render
        return jsonify(defaults), 200


@notifications_bp.route("/api/notification-prefs", methods=["POST"])
@login_required
def save_prefs():
    try:
        user_id = session["user_id"]
        data    = request.get_json() or {}

        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """INSERT INTO notification_prefs
                           (user_id, notif_applications, notif_reminders,
                            notif_reports, notif_job_posts, notif_activity)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON CONFLICT (user_id) DO UPDATE SET
                           notif_applications = EXCLUDED.notif_applications,
                           notif_reminders    = EXCLUDED.notif_reminders,
                           notif_reports      = EXCLUDED.notif_reports,
                           notif_job_posts    = EXCLUDED.notif_job_posts,
                           notif_activity     = EXCLUDED.notif_activity""",
                    (
                        user_id,
                        data.get("notif_applications", True),
                        data.get("notif_reminders",    True),
                        data.get("notif_reports",      False),
                        data.get("notif_job_posts",    True),
                        data.get("notif_activity",     True),
                    ),
                )
            conn.commit()
        return jsonify({"message": "Preferences saved."})
    except Exception as e:
        print("save_prefs error:", e)
        return jsonify({"error": str(e)}), 500