import os
import requests

LINKEDIN_CLIENT_ID     = os.getenv("LINKEDIN_CLIENT_ID")
LINKEDIN_CLIENT_SECRET = os.getenv("LINKEDIN_CLIENT_SECRET")
LINKEDIN_REDIRECT_URI  = os.getenv("LINKEDIN_REDIRECT_URI")

SCOPES = "openid profile email w_member_social"


def get_auth_url():
    return (
        "https://www.linkedin.com/oauth/v2/authorization"
        f"?response_type=code"
        f"&client_id={LINKEDIN_CLIENT_ID}"
        f"&redirect_uri={LINKEDIN_REDIRECT_URI}"
        f"&scope={SCOPES.replace(' ', '%20')}"
    )


def exchange_code_for_token(code: str) -> dict:
    """Exchange auth code for access token."""
    resp = requests.post(
        "https://www.linkedin.com/oauth/v2/accessToken",
        data={
            "grant_type":    "authorization_code",
            "code":          code,
            "redirect_uri":  LINKEDIN_REDIRECT_URI,
            "client_id":     LINKEDIN_CLIENT_ID,
            "client_secret": LINKEDIN_CLIENT_SECRET,
        },
    )
    resp.raise_for_status()
    return resp.json()


def get_user_urn(access_token: str) -> str:
    """Get LinkedIn member URN (needed to post)."""
    resp = requests.get(
        "https://api.linkedin.com/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    resp.raise_for_status()
    data = resp.json()
    return f"urn:li:person:{data['sub']}"


def _build_post_text(jd: dict, company_name: str, apply_url: str) -> str:
    """Build a well-formatted LinkedIn post from JD data."""

    title       = jd.get("jobTitle", "New Opening")
    address     = jd.get("address", "")
    job_mode    = jd.get("jobMode", "")
    job_type    = jd.get("jobType", "")
    experience  = jd.get("experience", "")
    department  = jd.get("department", "")
    summary     = jd.get("summary", "")
    education   = jd.get("requirements", "")

    skills   = jd.get("skills", [])
    benefits = jd.get("benefits", [])

    if isinstance(skills, str):
        skills = [s.strip() for s in skills.split(",") if s.strip()]
    if isinstance(benefits, str):
        benefits = [b.strip() for b in benefits.split(",") if b.strip()]

    lines = []

    # Header
    lines.append(f"🚀 We're Hiring: {title}!")
    if company_name:
        lines.append(f"🏢 {company_name}")
    lines.append("")

    # Quick-scan metadata (no salary)
    meta = []
    if address:    meta.append(f"📍 {address}")
    if job_mode:   meta.append(f"🏠 {job_mode}")
    if job_type:   meta.append(f"⏰ {job_type.title()}")
    if experience: meta.append(f"🎯 {experience} experience")
    if department: meta.append(f"🏛️  {department}")
    if meta:
        lines.extend(meta)
        lines.append("")

    # About the role
    if summary:
        lines.append("📋 About the Role:")
        lines.append(summary)
        lines.append("")

    # Skills
    if skills:
        lines.append("🛠️ Required Skills:")
        lines.append("  " + " • ".join(skills[:8]))
        lines.append("")

    # Education
    if education:
        lines.append(f"🎓 Education: {education}")
        lines.append("")

    # Benefits
    if benefits:
        lines.append("✨ What We Offer:")
        for b in benefits[:4]:
            lines.append(f"  ✅ {b}")
        lines.append("")

    # CTA — LinkedIn will auto-generate a rich link card from the URL
    lines.append("👉 Click the link to apply:")
    lines.append(apply_url)
    lines.append("")
    lines.append("#Hiring #JobOpening #" + title.replace(" ", "") + (" #" + department.replace(" ", "") if department else ""))

    return "\n".join(lines)


def post_job_to_linkedin(access_token: str, author_urn: str, jd: dict, apply_url: str,
                         company_name: str = "") -> str:
    """Post a JD as a LinkedIn share. Returns the post URN."""

    post_text = _build_post_text(jd, company_name, apply_url)

    payload = {
        "author": author_urn,
        "lifecycleState": "PUBLISHED",
        "specificContent": {
            "com.linkedin.ugc.ShareContent": {
                "shareCommentary": {"text": post_text},
                "shareMediaCategory": "NONE",
            }
        },
        "visibility": {"com.linkedin.ugc.MemberNetworkVisibility": "PUBLIC"},
    }

    resp = requests.post(
        "https://api.linkedin.com/v2/ugcPosts",
        headers={
            "Authorization":  f"Bearer {access_token}",
            "Content-Type":   "application/json",
            "X-Restli-Protocol-Version": "2.0.0",
        },
        json=payload,
    )
    resp.raise_for_status()
    return resp.headers.get("x-restli-id", "")