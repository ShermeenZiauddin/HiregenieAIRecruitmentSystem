import secrets
from datetime import datetime, timedelta

from pymongo import MongoClient
import os
from dotenv import load_dotenv

load_dotenv()


_client     = MongoClient(os.getenv("MONGODB_URI"))
_db         = _client["resume_cache"]
_invites    = _db["chat_invites"]

_TOKEN_EXPIRY_DAYS = 7


def create_chat_invite(
    candidate_name:  str,
    candidate_email: str,
    jd_id:           str,
    jd_title:        str,
    company_id:      int,
    hr_email:        str,
) -> str:
    token = secrets.token_urlsafe(32)

    _invites.insert_one({
        "token":           token,
        "candidate_name":  candidate_name,
        "candidate_email": candidate_email,
        "jd_id":           jd_id,
        "jd_title":        jd_title,
        "company_id":      company_id,
        "hr_email":        hr_email,       # forwarded to when candidate asks HR
        "created_at":      datetime.utcnow(),
        "expires_at":      datetime.utcnow() + timedelta(days=_TOKEN_EXPIRY_DAYS),
        "invite_sent":     True,
    })

    return token


def validate_chat_token(token: str) -> dict | None:
    invite = _invites.find_one({"token": token})
    if not invite:
        return None

    if datetime.utcnow() > invite["expires_at"]:
        return None

    return invite

# checks if invite exists to prevent duplicate invitations
def get_invite_by_candidate(candidate_email: str, jd_id: str) -> dict | None:
    return _invites.find_one({
        "candidate_email": candidate_email,
        "jd_id":           jd_id,
    })