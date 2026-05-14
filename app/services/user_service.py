import secrets
import string
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash, check_password_hash
from app.services.db_service import get_db_connection



def create_company(name: str, industry: str = None, website: str = None) -> dict:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO companies (name, industry, website)
                VALUES (%s, %s, %s)
                RETURNING id, name, industry, website
                """,
                (name, industry, website)
            )
            row = cur.fetchone()
        conn.commit()
    return {"id": row[0], "name": row[1], "industry": row[2], "website": row[3]}


def get_company_by_id(company_id: int) -> dict | None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, name, industry, website FROM companies WHERE id = %s",
                (company_id,)
            )
            row = cur.fetchone()
    if not row:
        return None
    return {"id": row[0], "name": row[1], "industry": row[2], "website": row[3]}


def update_company(company_id: int, name: str, industry: str = None,
                   website: str = None) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE companies SET name=%s, industry=%s, website=%s WHERE id=%s",
                (name, industry, website, company_id)
            )
        conn.commit()


# ── Users ─────────────────────────────────────────────────────────────

def get_user_by_email(email: str) -> dict | None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id, u.email, u.password, u.name, u.company_id,
                       u.role, c.name AS company_name
                FROM users u
                LEFT JOIN companies c ON c.id = u.company_id
                WHERE u.email = %s
                """,
                (email,)
            )
            row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0], "email": row[1], "password": row[2], "name": row[3],
        "company_id": row[4], "role": row[5], "company_name": row[6],
    }


def get_user_by_id(user_id: int) -> dict | None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT u.id, u.email, u.name, u.company_id,
                       u.role, c.name AS company_name
                FROM users u
                LEFT JOIN companies c ON c.id = u.company_id
                WHERE u.id = %s
                """,
                (user_id,)
            )
            row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0], "email": row[1], "name": row[2],
        "company_id": row[3], "role": row[4], "company_name": row[5],
    }


def get_company_members(company_id: int) -> list[dict]:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, email, role, created_at
                FROM users
                WHERE company_id = %s
                ORDER BY
                    CASE role WHEN 'admin' THEN 0 ELSE 1 END,
                    created_at ASC
                """,
                (company_id,)
            )
            rows = cur.fetchall()
    return [
        {
            "id": r[0], "name": r[1], "email": r[2],
            "role": r[3], "created_at": str(r[4]),
        }
        for r in rows
    ]


def verify_password(plain: str, hashed: str) -> bool:
    return check_password_hash(hashed, plain)


def create_user(email: str, password: str, name: str,
                company_id: int, role: str = "admin") -> dict:
    hashed = generate_password_hash(password)
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO users (email, password, name, company_id, role)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, email, name, company_id, role
                """,
                (email, hashed, name, company_id, role)
            )
            row = cur.fetchone()
        conn.commit()
    return {
        "id": row[0], "email": row[1], "name": row[2],
        "company_id": row[3], "role": row[4],
    }


def update_member_role(user_id: int, company_id: int, new_role: str) -> None:
    """Change a member's role. Scoped to company for safety."""
    if new_role not in ("admin", "member"):
        raise ValueError(f"Invalid role: {new_role}")
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET role = %s WHERE id = %s AND company_id = %s",
                (new_role, user_id, company_id)
            )
        conn.commit()


def update_password(user_id: int, new_password: str) -> None:
    hashed = generate_password_hash(new_password)
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE users SET password = %s WHERE id = %s",
                (hashed, user_id)
            )
        conn.commit()



def generate_temp_password(length: int = 12) -> str:
    alphabet = string.ascii_letters
    digits   = string.digits
    special  = "!@#$%^&*()"

    password = [
        secrets.choice(alphabet),
        secrets.choice(alphabet),
        secrets.choice(digits),
        secrets.choice(digits),
        secrets.choice(special),
    ]
    all_chars = alphabet + digits + special
    password += [secrets.choice(all_chars) for _ in range(length - len(password))]
    secrets.SystemRandom().shuffle(password)
    return "".join(password)


# create a new user account
def create_invitation(company_id: int, invited_by: int,
                      email: str, name: str, role: str = "member") -> dict:

    if role not in ("admin", "member"):
        role = "member"

    temp_password = generate_temp_password()
    token         = secrets.token_urlsafe(48)
    expires_at    = datetime.utcnow() + timedelta(days=7)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            hashed = generate_password_hash(temp_password)
            cur.execute(
                """
                INSERT INTO users (email, password, name, company_id, role)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id, email, name, company_id, role
                """,
                (email, hashed, name, company_id, role)
            )
            user_row = cur.fetchone()
            user_id  = user_row[0]

            cur.execute(
                """
                INSERT INTO invitations (company_id, invited_by, email, name, token, expires_at)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (company_id, invited_by, email, name, token, expires_at)
            )
        conn.commit()

    return {
        "user_id":       user_id,
        "email":         user_row[1],
        "name":          user_row[2],
        "role":          user_row[4],
        "temp_password": temp_password,
        "token":         token,
    }


def remove_member(user_id: int, company_id: int) -> None:
    """Delete a user, scoped to company so admins can't remove other companies' users."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM users WHERE id = %s AND company_id = %s",
                (user_id, company_id)
            )
        conn.commit()



def create_reset_token(user_id: int) -> str:
    token      = secrets.token_urlsafe(48)
    expires_at = datetime.utcnow() + timedelta(hours=1)

    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "DELETE FROM password_reset_tokens WHERE user_id = %s", (user_id,)
            )
            cur.execute(
                """
                INSERT INTO password_reset_tokens (user_id, token, expires_at)
                VALUES (%s, %s, %s)
                """,
                (user_id, token, expires_at)
            )
        conn.commit()
    return token


def get_valid_reset_token(token: str) -> dict | None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, user_id, expires_at, used
                FROM password_reset_tokens WHERE token = %s
                """,
                (token,)
            )
            row = cur.fetchone()
    if not row:
        return None
    token_id, user_id, expires_at, used = row
    if used or datetime.utcnow() > expires_at:
        return None
    return {"id": token_id, "user_id": user_id}


def mark_token_used(token: str) -> None:
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE password_reset_tokens SET used = TRUE WHERE token = %s", (token,)
            )
        conn.commit()