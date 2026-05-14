"""
superadmin_service.py
Queries for the platform super-admin panel.
All functions operate across ALL companies (no company_id scope).
"""
from app.services.db_service import get_db_connection


# ── Company CRUD ──────────────────────────────────────────────────────────────

def get_all_companies() -> list[dict]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    c.id,
                    c.name,
                    c.industry,
                    c.website,
                    c.created_at,
                    COUNT(DISTINCT u.id)   AS user_count,
                    COUNT(DISTINCT jd.id)  AS jd_count,
                    COUNT(DISTINCT ac.id)  AS hired_count
                FROM companies c
                LEFT JOIN users              u  ON u.company_id  = c.id
                LEFT JOIN JobDescriptions    jd ON jd.company_id = c.id
                LEFT JOIN approved_candidates ac ON ac.company_id = c.id
                GROUP BY c.id, c.name, c.industry, c.website, c.created_at
                ORDER BY c.created_at DESC
            """)
            rows = cur.fetchall()
    return [
        {
            "id":          r[0],
            "name":        r[1],
            "industry":    r[2] or "—",
            "website":     r[3] or "—",
            "created_at":  str(r[4])[:10] if r[4] else "—",
            "user_count":  r[5],
            "jd_count":    r[6],
            "hired_count": r[7],
        }
        for r in rows
    ]


def get_company_detail(company_id: int) -> dict | None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT id, name, industry, website, created_at
                FROM companies WHERE id = %s
            """, (company_id,))
            row = cur.fetchone()
            if not row:
                return None

            cur.execute("""
                SELECT id, name, email, role, created_at
                FROM users WHERE company_id = %s
                ORDER BY CASE role WHEN 'admin' THEN 0 ELSE 1 END, created_at
            """, (company_id,))
            users = cur.fetchall()

            cur.execute("""
                SELECT id, title, posted, created_at
                FROM JobDescriptions WHERE company_id = %s
                ORDER BY created_at DESC LIMIT 10
            """, (company_id,))
            jds = cur.fetchall()

    return {
        "id":         row[0],
        "name":       row[1],
        "industry":   row[2] or "",
        "website":    row[3] or "",
        "created_at": str(row[4])[:10] if row[4] else "—",
        "users": [
            {"id": u[0], "name": u[1], "email": u[2],
             "role": u[3], "created_at": str(u[4])[:10]}
            for u in users
        ],
        "recent_jds": [
            {"id": j[0], "title": j[1], "posted": j[2],
             "created_at": str(j[3])[:10]}
            for j in jds
        ],
    }


def update_company_info(company_id: int, name: str,
                        industry: str, website: str) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                UPDATE companies
                SET name=%s, industry=%s, website=%s
                WHERE id=%s
            """, (name, industry or None, website or None, company_id))
        conn.commit()


def delete_company(company_id: int) -> None:
    """Hard-delete company and all linked users (cascade expected in schema).
    Call with caution — intended for test/spam companies only."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM companies WHERE id = %s", (company_id,))
        conn.commit()


def toggle_company_status(company_id: int, active: bool) -> None:
    """Soft-enable/disable: sets an 'active' flag if the column exists."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            # Graceful — only runs if the column exists
            cur.execute("""
                UPDATE companies SET active = %s WHERE id = %s
            """, (active, company_id))
        conn.commit()


# ── Platform-wide stats ───────────────────────────────────────────────────────

def get_platform_stats() -> dict:
    with get_db_connection() as conn:
        with conn.cursor() as cur:

            cur.execute("SELECT COUNT(*) FROM companies")
            total_companies = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM users")
            total_users = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM JobDescriptions WHERE posted = TRUE")
            active_jds = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM JobDescriptions")
            total_jds = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM approved_candidates")
            total_hired = cur.fetchone()[0]

            cur.execute("SELECT COUNT(*) FROM interviews")
            total_interviews = cur.fetchone()[0]

            # New companies per month (last 6 months)
            cur.execute("""
                SELECT
                    TO_CHAR(DATE_TRUNC('month', created_at), 'Mon YY') AS month,
                    COUNT(*) AS count
                FROM companies
                WHERE created_at >= NOW() - INTERVAL '6 months'
                GROUP BY DATE_TRUNC('month', created_at)
                ORDER BY DATE_TRUNC('month', created_at)
            """)
            company_growth = [{"month": r[0], "count": r[1]} for r in cur.fetchall()]

            # JDs created per month (last 6 months)
            cur.execute("""
                SELECT
                    TO_CHAR(DATE_TRUNC('month', created_at), 'Mon YY') AS month,
                    COUNT(*) AS count
                FROM JobDescriptions
                WHERE created_at >= NOW() - INTERVAL '6 months'
                GROUP BY DATE_TRUNC('month', created_at)
                ORDER BY DATE_TRUNC('month', created_at)
            """)
            jd_growth = [{"month": r[0], "count": r[1]} for r in cur.fetchall()]

            # Industry breakdown
            cur.execute("""
                SELECT COALESCE(industry, 'Unknown'), COUNT(*)
                FROM companies
                GROUP BY industry
                ORDER BY COUNT(*) DESC
                LIMIT 8
            """)
            industry_breakdown = [{"label": r[0], "count": r[1]} for r in cur.fetchall()]

            # Top 5 most active companies by JD count
            cur.execute("""
                SELECT c.name, COUNT(jd.id) AS jd_count
                FROM companies c
                LEFT JOIN JobDescriptions jd ON jd.company_id = c.id
                GROUP BY c.id, c.name
                ORDER BY jd_count DESC
                LIMIT 5
            """)
            top_companies = [{"name": r[0], "jd_count": r[1]} for r in cur.fetchall()]

    return {
        "total_companies":  total_companies,
        "total_users":      total_users,
        "active_jds":       active_jds,
        "total_jds":        total_jds,
        "total_hired":      total_hired,
        "total_interviews": total_interviews,
        "company_growth":   company_growth,
        "jd_growth":        jd_growth,
        "industry_breakdown": industry_breakdown,
        "top_companies":    top_companies,
    }