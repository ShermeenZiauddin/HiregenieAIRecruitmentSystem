import os
import base64
import sendgrid
from sendgrid.helpers.mail import Mail, Email, To, Content, Attachment, FileContent, FileName, FileType, Disposition


def _build_email(from_email: str, from_name: str, to_email: str, to_name: str,
                 subject: str, plain: str, html: str) -> Mail:
    message = Mail(
        from_email=Email(from_email, from_name),
        to_emails=To(to_email, to_name),
        subject=subject,
    )
    message.content = [
        Content("text/plain", plain),
        Content("text/html",  html),
    ]
    return message

def _send(message: Mail) -> None:
    api_key = os.environ.get("SENDGRID_API_KEY")
    if not api_key:
        raise RuntimeError("SENDGRID_API_KEY must be set in .env")

    sg       = sendgrid.SendGridAPIClient(api_key=api_key)
    response = sg.send(message)

    if response.status_code == 403:
        raise RuntimeError(
            "SendGrid 403 Forbidden: The sender email is not verified. "
        )

    if response.status_code not in (200, 202):
        raise RuntimeError(
            f"SendGrid error {response.status_code}: {response.body}"
        )


# Generate PDF
def _generate_offer_pdf(candidate_name: str, job_title: str, company_name: str,
                        salary=None, joining_date: str = None,
                        document_text: str = None) -> bytes:
    """
    Generate a professional offer-letter / onboarding-document PDF.
    Returns raw PDF bytes.
    """
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (SimpleDocTemplate, Paragraph, Spacer,
                                    Table, TableStyle, HRFlowable)
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    import io, datetime as dt

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=2.5*cm, rightMargin=2.5*cm,
        topMargin=2.2*cm, bottomMargin=2.2*cm,
    )

    # ── Colour palette ──
    INDIGO  = colors.HexColor("#4f46e5")
    PURPLE  = colors.HexColor("#7c3aed")
    DARK    = colors.HexColor("#1f2937")
    GRAY    = colors.HexColor("#6b7280")
    LGRAY   = colors.HexColor("#f5f3ff")
    GREEN   = colors.HexColor("#16a34a")
    LGREEN  = colors.HexColor("#f0fdf4")
    WHITE   = colors.white
    BORDER  = colors.HexColor("#e0d9ff")

    styles = getSampleStyleSheet()

    H1 = ParagraphStyle("H1", parent=styles["Normal"],
                        fontSize=22, textColor=WHITE,
                        fontName="Helvetica-Bold", alignment=TA_CENTER, leading=28)
    SUB = ParagraphStyle("SUB", parent=styles["Normal"],
                         fontSize=11, textColor=colors.HexColor("#c7d2fe"),
                         alignment=TA_CENTER, leading=16)
    HEADING = ParagraphStyle("HEADING", parent=styles["Normal"],
                              fontSize=14, textColor=DARK,
                              fontName="Helvetica-Bold", leading=20, spaceAfter=6)
    BODY = ParagraphStyle("BODY", parent=styles["Normal"],
                           fontSize=11, textColor=DARK,
                           leading=18, spaceAfter=4)
    LABEL = ParagraphStyle("LABEL", parent=styles["Normal"],
                            fontSize=10, textColor=GRAY, leading=16)
    VALUE = ParagraphStyle("VALUE", parent=styles["Normal"],
                            fontSize=11, textColor=DARK,
                            fontName="Helvetica-Bold", leading=16)
    SECTION_HDR = ParagraphStyle("SECTION_HDR", parent=styles["Normal"],
                                  fontSize=9, textColor=INDIGO,
                                  fontName="Helvetica-Bold",
                                  leading=14, spaceAfter=6,
                                  textTransform="uppercase")

    story = []

    header_data = [[
        Paragraph("🧞 HireGenie", H1),
        Paragraph("OFFER LETTER", SUB),
    ]]
    header_tbl = Table(header_data, colWidths=["100%"])
    header_tbl.setStyle(TableStyle([
        ("BACKGROUND",  (0, 0), (-1, -1), INDIGO),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [INDIGO]),
        ("TOPPADDING",  (0, 0), (-1, -1), 18),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 18),
        ("LEFTPADDING", (0, 0), (-1, -1), 16),
        ("RIGHTPADDING",(0, 0), (-1, -1), 16),
        ("ROUNDEDCORNERS", (0, 0), (-1, -1), [8, 8, 0, 0]),
    ]))
    story.append(header_tbl)
    story.append(Spacer(1, 0.5*cm))

    # ── Date line ──
    today_str = dt.date.today().strftime("%B %d, %Y")
    story.append(Paragraph(today_str, LABEL))
    story.append(Spacer(1, 0.3*cm))

    # ── Salutation ──
    story.append(Paragraph(f"Dear <b>{candidate_name}</b>,", BODY))
    story.append(Spacer(1, 0.2*cm))
    story.append(Paragraph(
        f"We are delighted to offer you the position of <b>{job_title}</b> at "
        f"<b>{company_name}</b>. After careful consideration of your qualifications "
        "and your impressive interview performance, we are confident you will be a "
        "valuable addition to our team.",
        BODY,
    ))
    story.append(Spacer(1, 0.5*cm))

    # ── Offer details table ──
    story.append(Paragraph("OFFER DETAILS", SECTION_HDR))
    salary_str = f"PKR {int(float(salary)):,} / month" if salary else "As per discussion"
    start_str  = joining_date if joining_date else "To be confirmed by HR"
    details_rows = [
        [Paragraph("Position",    LABEL), Paragraph(job_title,    VALUE)],
        [Paragraph("Company",     LABEL), Paragraph(company_name, VALUE)],
        [Paragraph("Salary",      LABEL), Paragraph(salary_str,   VALUE)],
        [Paragraph("Start Date",  LABEL), Paragraph(start_str,    VALUE)],
    ]
    details_tbl = Table(details_rows, colWidths=[4*cm, None])
    details_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, -1), LGRAY),
        ("BOX",          (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID",    (0, 0), (-1, -1), 0.25, BORDER),
        ("TOPPADDING",   (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 8),
        ("LEFTPADDING",  (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
        ("ROUNDEDCORNERS",(0, 0),(-1, -1), [6, 6, 6, 6]),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
    ]))
    story.append(details_tbl)
    story.append(Spacer(1, 0.5*cm))

    # ── Onboarding document body (if provided) ──
    if document_text and document_text.strip():
        story.append(HRFlowable(width="100%", thickness=0.5,
                                color=BORDER, spaceAfter=10))
        story.append(Paragraph("ONBOARDING INFORMATION", SECTION_HDR))

        # ── Candidate info card ──
        salary_str_card = f"PKR {int(float(salary)):,}/month" if salary else "As per offer letter"
        start_str_card  = joining_date if joining_date else "To be confirmed"
        info_rows = [
            [Paragraph("Employee",   LABEL), Paragraph(f"<b>{candidate_name}</b>", VALUE)],
            [Paragraph("Position",   LABEL), Paragraph(f"<b>{job_title}</b>",      VALUE)],
            [Paragraph("Company",    LABEL), Paragraph(f"<b>{company_name}</b>",   VALUE)],
            [Paragraph("Salary",     LABEL), Paragraph(f"<b>{salary_str_card}</b>", VALUE)],
            [Paragraph("Start Date", LABEL), Paragraph(f"<b>{start_str_card}</b>", VALUE)],
        ]
        info_tbl = Table(info_rows, colWidths=[3.5*cm, None])
        info_tbl.setStyle(TableStyle([
            ("BACKGROUND",    (0, 0), (-1, -1), LGRAY),
            ("BOX",           (0, 0), (-1, -1), 0.5, BORDER),
            ("INNERGRID",     (0, 0), (-1, -1), 0.25, BORDER),
            ("TOPPADDING",    (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING",   (0, 0), (-1, -1), 12),
            ("RIGHTPADDING",  (0, 0), (-1, -1), 12),
            ("VALIGN",        (0, 0), (-1, -1), "MIDDLE"),
        ]))
        story.append(info_tbl)
        story.append(Spacer(1, 0.4*cm))

        SECTION_HEADING = ParagraphStyle("SECTION_HEADING", parent=styles["Normal"],
                                          fontSize=13, textColor=INDIGO,
                                          fontName="Helvetica-Bold", leading=20,
                                          spaceBefore=10, spaceAfter=4,
                                          borderPad=0)

        def _md_to_rl(text):
            """Convert markdown inline formatting to ReportLab XML and strip stray asterisks."""
            import re
            # Convert **bold** and __bold__ -> <b>bold</b>
            text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', text)
            text = re.sub(r'__(.+?)__',       r'<b>\1</b>', text)
            # Convert *italic* and _italic_ -> <i>italic</i>
            text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'<i>\1</i>', text)
            text = re.sub(r'(?<!_)_(?!_)(.+?)(?<!_)_(?!_)', r'<i>\1</i>', text)
            # Strip any leftover lone asterisks
            text = re.sub(r'(?<![<>])\*+', '', text)
            return text

        # Filter out lines that are just the candidate info block (already shown in card above)
        _skip_patterns = [
            candidate_name, job_title, company_name,
            "Monthly Salary", "Start Date",
        ]

        for line in document_text.split("\n"):
            line = line.strip()
            if not line:
                story.append(Spacer(1, 0.15*cm))
                continue
            # Skip lines that duplicate the info card
            if any(p in line for p in _skip_patterns) and len(line) < 80 and "Dear" not in line:
                continue
            # Render markdown-style headers
            if line.startswith("##"):
                clean = _md_to_rl(line.lstrip('#').strip())
                story.append(HRFlowable(width="100%", thickness=0.3,
                                        color=BORDER, spaceAfter=4))
                story.append(Paragraph(clean, SECTION_HEADING))
            elif line.startswith("#"):
                clean = _md_to_rl(line.lstrip('#').strip())
                story.append(Paragraph(clean, HEADING))
            elif line.startswith("- ") or line.startswith("* "):
                clean = _md_to_rl(line[2:].strip())
                story.append(Paragraph(f"• {clean}", BODY))
            else:
                story.append(Paragraph(_md_to_rl(line), BODY))
        story.append(Spacer(1, 0.4*cm))

    # ── Documents checklist ──
    story.append(HRFlowable(width="100%", thickness=0.5, color=BORDER, spaceAfter=10))
    story.append(Paragraph("DOCUMENTS TO BRING ON DAY 1", SECTION_HDR))
    docs = [
        "CNIC — Original + 2 photocopies",
        "Educational Certificates — Originals + copies",
        "Experience Letters — From all previous employers",
        "2 Passport-size Photographs",
        "Bank Account Details — For payroll setup",
    ]
    docs_rows = [[Paragraph(f"• {d}", BODY)] for d in docs]
    docs_tbl = Table(docs_rows, colWidths=["100%"])
    docs_tbl.setStyle(TableStyle([
        ("BACKGROUND",   (0, 0), (-1, -1), LGREEN),
        ("BOX",          (0, 0), (-1, -1), 0.5, colors.HexColor("#bbf7d0")),
        ("TOPPADDING",   (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 6),
        ("LEFTPADDING",  (0, 0), (-1, -1), 14),
        ("RIGHTPADDING", (0, 0), (-1, -1), 14),
    ]))
    story.append(docs_tbl)
    story.append(Spacer(1, 0.5*cm))

    # ── Closing ──
    story.append(Paragraph(
        "We look forward to welcoming you to the team. Please reply to this email "
        "to confirm your acceptance of this offer.",
        BODY,
    ))
    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph("Warm regards,", BODY))
    story.append(Paragraph(f"<b>{company_name} HR Team</b>", BODY))
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=GRAY, spaceAfter=6))
    story.append(Paragraph(
        "This offer letter was generated via HireGenie AI Recruitment Platform.",
        ParagraphStyle("FOOT", parent=styles["Normal"],
                       fontSize=8, textColor=GRAY, alignment=TA_CENTER),
    ))

    doc.build(story)
    return buf.getvalue()



def send_reset_email(to_email: str, to_name: str, reset_url: str) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")

    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    plain = f"""Hi {to_name},

We received a request to reset your HireGenie password.

Reset link (valid for 1 hour):
{reset_url}

If you didn't request this, ignore this email.

— The HireGenie Team
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">Reset your password</h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        Hi <strong>{to_name}</strong>,<br><br>
        Click below to reset your password. This link expires in <strong>1 hour</strong>.
      </p>
      <div style="text-align:center;margin:28px 0;">
        <a href="{reset_url}"
           style="display:inline-block;padding:12px 28px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">Reset Password</a>
      </div>
      <p style="color:#9ca3af;font-size:12px;">
        Or copy: <a href="{reset_url}" style="color:#4f46e5;word-break:break-all;">{reset_url}</a>
      </p>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#d1d5db;font-size:12px;">
        If you didn't request this, you can safely ignore this email.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       "Reset your HireGenie password", plain, html))



def send_invite_email(to_email: str, to_name: str,
                      invited_by_name: str, company_name: str,
                      temp_password: str, login_url: str) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    plain = f"""Hi {to_name},

{invited_by_name} has invited you to join {company_name} on HireGenie.

Your login credentials:
  Email:    {to_email}
  Password: {temp_password}

Login here: {login_url}

For security, please change your password after your first login via Settings → Change Password.

— The HireGenie Team
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">You've been invited!</h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        Hi <strong>{to_name}</strong>,<br><br>
        <strong>{invited_by_name}</strong> has invited you to join
        <strong>{company_name}</strong>'s recruitment portal on HireGenie.
      </p>
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:8px;
                  padding:16px 20px;margin:20px 0;">
        <p style="margin:0 0 8px 0;font-size:13px;font-weight:600;color:#4f46e5;">
          Your Login Credentials
        </p>
        <p style="margin:4px 0;font-size:13px;color:#374151;">
          <strong>Email:</strong> {to_email}
        </p>
        <p style="margin:4px 0;font-size:13px;color:#374151;">
          <strong>Temporary Password:</strong>
          <span style="font-family:monospace;background:#ede9fe;padding:2px 6px;
                       border-radius:4px;">{temp_password}</span>
        </p>
      </div>
      <div style="text-align:center;margin:24px 0;">
        <a href="{login_url}"
           style="display:inline-block;padding:12px 28px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">Login to HireGenie</a>
      </div>
      <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:8px;
                  padding:12px 16px;margin-top:4px;">
        <p style="margin:0;font-size:12px;color:#92400e;">
          ⚠️ For your security, please change this temporary password after logging in
          via <strong>Settings → Change Password</strong>.
        </p>
      </div>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#d1d5db;font-size:12px;">
        If you weren't expecting this invitation, you can safely ignore this email.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       f"You've been invited to join {company_name} on HireGenie",
                       plain, html))
    


def send_interview_invite(to_email: str, to_name: str,
                          job_title: str, interview_date: str,
                          interview_time: str, meeting_type: str,
                          interviewer_name: str, company_name: str,
                          meeting_link: str = None,
                          is_reschedule: bool = False) -> None:
    import os
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    meeting_icon  = {"video": "💻", "in-person": "🏢", "phone": "📞"}.get(meeting_type, "📅")
    meeting_label = {"video": "Video Call", "in-person": "In-Person", "phone": "Phone Call"}.get(meeting_type, meeting_type)

    subject_prefix = "Interview Rescheduled" if is_reschedule else "Interview Invitation"
    greeting_line  = (
        f"Your interview with <strong>{company_name}</strong> has been <strong>rescheduled</strong>. "
        "Please see the updated details below."
        if is_reschedule else
        f"We are pleased to invite you for an interview at <strong>{company_name}</strong> "
        f"for the position of <strong>{job_title}</strong>."
    )

    link_plain = ""
    if meeting_link and meeting_type == "video":
        link_plain = f"\n  Meeting Link: {meeting_link}\n"

    plain = f"""Hi {to_name},

{"Your interview has been rescheduled." if is_reschedule else "Congratulations!"} Please find the {"updated " if is_reschedule else ""}interview details below.

Interview Details:
  Position:    {job_title}
  Date:        {interview_date}
  Time:        {interview_time}
  Format:      {meeting_label}{link_plain}
  Interviewer: {interviewer_name}

{"The previous meeting link is no longer valid. Please use the new link above to join the interview." if is_reschedule and meeting_link else ""}
Please confirm your availability by replying to this email.

Best regards,
{interviewer_name}
{company_name} Recruitment Team
"""

    if meeting_link and meeting_type == "video":
        link_row = f"""
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:120px;">🔗 Meeting Link</td>
            <td style="padding:6px 0;">
              <a href="{meeting_link}"
                 style="color:#4f46e5;font-weight:600;word-break:break-all;">{meeting_link}</a>
            </td>
          </tr>"""
        join_btn = f"""
      <div style="text-align:center;margin:20px 0;">
        <a href="{meeting_link}"
           style="display:inline-block;padding:12px 32px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">
          💻 Join Interview
        </a>
      </div>
      {"<div style='background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 16px;margin-bottom:16px;'><p style='margin:0;font-size:12px;color:#92400e;'>⚠️ This is an updated meeting link. The previous link is no longer valid.</p></div>" if is_reschedule else ""}"""
    else:
        link_row  = ""
        join_btn  = ""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:520px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
      <p style="color:#c7d2fe;margin:6px 0 0;font-size:13px;">{"Interview Rescheduled" if is_reschedule else "Interview Invitation"}</p>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">
        {"📅 Your interview has been rescheduled" if is_reschedule else f"Congratulations, {to_name}! 🎉"}
      </h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">{greeting_line}</p>
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:10px;
                  padding:20px 24px;margin:24px 0;">
        <p style="margin:0 0 12px;font-size:13px;font-weight:700;color:#4f46e5;
                  text-transform:uppercase;letter-spacing:0.05em;">{"Updated " if is_reschedule else ""}Interview Details</p>
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:120px;">📋 Position</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{job_title}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">📅 Date</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interview_date}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">🕐 Time</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interview_time}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">{meeting_icon} Format</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{meeting_label}</td>
          </tr>{link_row}
          <tr>
            <td style="padding:6px 0;color:#6b7280;">👤 Interviewer</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interviewer_name}</td>
          </tr>
        </table>
      </div>
      {join_btn}
      <p style="color:#6b7280;font-size:13px;line-height:1.6;">
        Please reply to this email to confirm your availability.<br>
        We look forward to speaking with you!
      </p>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#9ca3af;font-size:12px;">
        This invitation was sent via HireGenie Recruitment Platform.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       f"{subject_prefix} – {job_title} at {company_name}",
                       plain, html))


# ── Offer Letter email (with PDF attachment) ──────────────────────────

def send_offer_letter(to_email: str, to_name: str, job_title: str,
                      salary=None, company_name: str = "HireGenie",
                      joining_date: str = None) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    salary_str = f"PKR {int(float(salary)):,}/month" if salary else "As per discussion"
    start_str  = joining_date if joining_date else "To be confirmed by HR"

    plain = f"""Congratulations, {to_name}!

We are thrilled to offer you the position of {job_title} at {company_name}.

  Position:   {job_title}
  Salary:     {salary_str}
  Start Date: {start_str}

Please find your official offer letter attached as a PDF.

Documents to bring on Day 1:
  1. CNIC (Original + 2 copies)
  2. Educational Certificates (Originals + copies)
  3. Experience Letters from previous employers
  4. 2 Passport-size Photographs
  5. Bank Account Details (for payroll setup)

Please reply to this email to confirm your acceptance.

Best regards,
{company_name} HR Team
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:540px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
      <p style="color:#c7d2fe;margin:6px 0 0;font-size:13px;">Offer Letter</p>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:20px;color:#1f2937;margin-top:0;">🎉 Congratulations, {to_name}!</h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.7;">
        We are delighted to extend this offer of employment to you at
        <strong>{company_name}</strong>. Please find your official offer letter
        <strong>attached as a PDF</strong> to this email.
      </p>
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:10px;
                  padding:20px 24px;margin:24px 0;">
        <p style="margin:0 0 12px;font-size:13px;font-weight:700;color:#4f46e5;
                  text-transform:uppercase;letter-spacing:0.05em;">Offer Summary</p>
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:130px;">📋 Position</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{job_title}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">🏢 Company</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{company_name}</td>
          </tr>
          {"<tr><td style='padding:6px 0;color:#6b7280;'>💰 Salary</td><td style='padding:6px 0;color:#1f2937;font-weight:600;'>" + salary_str + "</td></tr>" if salary else ""}
          {"<tr><td style='padding:6px 0;color:#6b7280;'>📅 Start Date</td><td style='padding:6px 0;color:#1f2937;font-weight:600;'>" + start_str + "</td></tr>" if joining_date else ""}
        </table>
      </div>
      <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:10px;
                  padding:20px 24px;margin:24px 0;">
        <p style="margin:0 0 12px;font-size:13px;font-weight:700;color:#16a34a;
                  text-transform:uppercase;letter-spacing:0.05em;">📎 Documents to Bring on Day 1</p>
        <ul style="margin:0;padding-left:20px;font-size:14px;color:#374151;line-height:2;">
          <li><strong>CNIC</strong> — Original + 2 photocopies</li>
          <li><strong>Educational Certificates</strong> — Originals + copies</li>
          <li><strong>Experience Letters</strong> — From previous employers</li>
          <li><strong>2 Passport-size Photographs</strong></li>
          <li><strong>Bank Account Details</strong> — For payroll setup</li>
        </ul>
      </div>
      <p style="color:#6b7280;font-size:13px;line-height:1.7;">
        Please reply to confirm your acceptance. We look forward to welcoming you aboard! 🚀
      </p>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#9ca3af;font-size:12px;">
        This offer was extended via HireGenie Recruitment Platform.
      </p>
    </div>
  </div>
</body>
</html>"""

    message = _build_email(from_email, from_name, to_email, to_name,
                           f"🎉 Congratulations! Job Offer – {job_title} at {company_name}",
                           plain, html)

    pdf_bytes = _generate_offer_pdf(
        candidate_name=to_name, job_title=job_title,
        company_name=company_name, salary=salary, joining_date=joining_date,
    )
    attachment = Attachment(
        FileContent(base64.b64encode(pdf_bytes).decode()),
        FileName(f"Offer_Letter_{to_name.replace(' ', '_')}.pdf"),
        FileType("application/pdf"),
        Disposition("attachment"),
    )
    message.attachment = attachment
    _send(message)


def send_onboarding_email(to_email: str, to_name: str, job_title: str,
                          salary=None, company_name: str = "HireGenie",
                          document_text: str = "", joining_date: str = None) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    salary_line_plain  = f"\n  Monthly Salary: PKR {int(float(salary)):,}" if salary else ""
    joining_date_plain = f"\n  Start Date:     {joining_date}" if joining_date else ""

    plain = f"""Congratulations, {to_name}! 🎉

Welcome to {company_name}! We are thrilled to have you join us as {job_title}.{salary_line_plain}{joining_date_plain}

Your personalised onboarding document is attached as a PDF to this email.

Documents to bring on Day 1:
  • CNIC — Original + 2 photocopies
  • Educational Certificates — Originals + copies
  • Experience Letters — From previous employers
  • 2 Passport-size Photographs
  • Bank Account Details — For payroll setup

We look forward to welcoming you aboard!

Best regards,
{company_name} HR Team
"""

    salary_row_html = f"""
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:140px;">💰 Monthly Salary</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">PKR {int(float(salary)):,}</td>
          </tr>""" if salary else ""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:580px;margin:auto;background:#fff;border-radius:14px;
              box-shadow:0 2px 12px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(135deg,#4f46e5,#7c3aed);padding:32px;text-align:center;">
      <h1 style="color:#fff;margin:0 0 4px;font-size:24px;">🧞 HireGenie</h1>
      <p style="color:#c7d2fe;margin:0;font-size:13px;letter-spacing:0.05em;">ONBOARDING WELCOME LETTER</p>
    </div>
    <div style="padding:36px 32px;">
      <div style="background:linear-gradient(135deg,#ecfdf5,#f0fdf4);border:1px solid #bbf7d0;
                  border-radius:12px;padding:20px 24px;margin-bottom:28px;text-align:center;">
        <p style="font-size:22px;margin:0 0 4px;">🎉</p>
        <h2 style="color:#065f46;font-size:20px;margin:0 0 6px;">Congratulations, {to_name}!</h2>
        <p style="color:#047857;font-size:14px;margin:0;">Welcome to the <strong>{company_name}</strong> family!</p>
      </div>
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:12px;
                  padding:20px 24px;margin-bottom:28px;">
        <p style="margin:0 0 14px;font-size:12px;font-weight:700;color:#4f46e5;
                  text-transform:uppercase;letter-spacing:0.08em;">Your Offer Details</p>
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:140px;">📋 Position</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{job_title}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">🏢 Company</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{company_name}</td>
          </tr>{salary_row_html}
          <tr>
            <td style="padding:6px 0;color:#6b7280;">📅 Start Date</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{joining_date if joining_date else "To be confirmed by HR"}</td>
          </tr>
        </table>
      </div>
      <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:12px;
                  padding:16px 20px;margin-bottom:28px;">
        <p style="margin:0;font-size:14px;color:#92400e;">
          📎 Your personalised <strong>onboarding document</strong> is attached as a PDF to this email. Please review it before your first day.
        </p>
      </div>
      <div style="background:#f0fdf4;border:1px solid #bbf7d0;border-radius:12px;
                  padding:20px 24px;margin-bottom:28px;">
        <p style="margin:0 0 14px;font-size:12px;font-weight:700;color:#16a34a;
                  text-transform:uppercase;letter-spacing:0.08em;">📎 Documents to Bring on Day 1</p>
        <ul style="margin:0;padding-left:20px;font-size:14px;color:#374151;line-height:2.2;">
          <li><strong>CNIC</strong> — Original + 2 photocopies</li>
          <li><strong>Educational Certificates</strong> — Originals + copies</li>
          <li><strong>Experience Letters</strong> — From all previous employers</li>
          <li><strong>2 Passport-size Photographs</strong></li>
          <li><strong>Bank Account Details</strong> — For payroll setup</li>
        </ul>
      </div>
      <p style="color:#6b7280;font-size:13px;line-height:1.8;margin-bottom:28px;">
        If you have any questions, please reply to this email. We can't wait to have you on board! 🚀
      </p>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:0 0 20px;">
      <p style="color:#9ca3af;font-size:11px;text-align:center;">
        This onboarding letter was sent via HireGenie AI Recruitment Platform.
      </p>
    </div>
  </div>
</body>
</html>"""

    message = _build_email(from_email, from_name, to_email, to_name,
                           f"🎉 Welcome to {company_name} — Your Onboarding Letter",
                           plain, html)

    pdf_bytes = _generate_offer_pdf(
        candidate_name=to_name, job_title=job_title,
        company_name=company_name, salary=salary,
        joining_date=joining_date, document_text=document_text,
    )
    attachment = Attachment(
        FileContent(base64.b64encode(pdf_bytes).decode()),
        FileName(f"Onboarding_Letter_{to_name.replace(' ', '_')}.pdf"),
        FileType("application/pdf"),
        Disposition("attachment"),
    )
    message.attachment = attachment
    _send(message)


def send_reset_email(to_email: str, to_name: str, reset_url: str) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")

    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    plain = f"""Hi {to_name},

We received a request to reset your HireGenie password.

Reset link (valid for 1 hour):
{reset_url}

If you didn't request this, ignore this email.

— The HireGenie Team
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">Reset your password</h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        Hi <strong>{to_name}</strong>,<br><br>
        Click below to reset your password. This link expires in <strong>1 hour</strong>.
      </p>
      <div style="text-align:center;margin:28px 0;">
        <a href="{reset_url}"
           style="display:inline-block;padding:12px 28px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">Reset Password</a>
      </div>
      <p style="color:#9ca3af;font-size:12px;">
        Or copy: <a href="{reset_url}" style="color:#4f46e5;word-break:break-all;">{reset_url}</a>
      </p>
      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#d1d5db;font-size:12px;">
        If you didn't request this, you can safely ignore this email.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       "Reset your HireGenie password", plain, html))


# Invite email to member
def send_invite_email(to_email: str, to_name: str,
                      invited_by_name: str, company_name: str,
                      temp_password: str, login_url: str) -> None:
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    plain = f"""Hi {to_name},

{invited_by_name} has invited you to join {company_name} on HireGenie.

Your login credentials:
  Email:    {to_email}
  Password: {temp_password}

Login here: {login_url}

For security, please change your password after your first login via Settings → Change Password.

— The HireGenie Team
"""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:480px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">You've been invited!</h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">
        Hi <strong>{to_name}</strong>,<br><br>
        <strong>{invited_by_name}</strong> has invited you to join
        <strong>{company_name}</strong>'s recruitment portal on HireGenie.
      </p>

      <!-- Credentials box -->
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:8px;
                  padding:16px 20px;margin:20px 0;">
        <p style="margin:0 0 8px 0;font-size:13px;font-weight:600;color:#4f46e5;">
          Your Login Credentials
        </p>
        <p style="margin:4px 0;font-size:13px;color:#374151;">
          <strong>Email:</strong> {to_email}
        </p>
        <p style="margin:4px 0;font-size:13px;color:#374151;">
          <strong>Temporary Password:</strong>
          <span style="font-family:monospace;background:#ede9fe;padding:2px 6px;
                       border-radius:4px;">{temp_password}</span>
        </p>
      </div>

      <div style="text-align:center;margin:24px 0;">
        <a href="{login_url}"
           style="display:inline-block;padding:12px 28px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">Login to HireGenie</a>
      </div>

      <div style="background:#fffbeb;border:1px solid #fde68a;border-radius:8px;
                  padding:12px 16px;margin-top:4px;">
        <p style="margin:0;font-size:12px;color:#92400e;">
          ⚠️ For your security, please change this temporary password after logging in
          via <strong>Settings → Change Password</strong>.
        </p>
      </div>

      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#d1d5db;font-size:12px;">
        If you weren't expecting this invitation, you can safely ignore this email.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       f"You've been invited to join {company_name} on HireGenie",
                       plain, html))
    


def send_interview_invite(to_email: str, to_name: str,
                          job_title: str, interview_date: str,
                          interview_time: str, meeting_type: str,
                          interviewer_name: str, company_name: str,
                          meeting_link: str = None,
                          is_reschedule: bool = False) -> None:
    import os
    from_email = os.environ.get("MAIL_FROM_EMAIL")
    from_name  = os.environ.get("MAIL_FROM_NAME", "HireGenie")
    if not from_email:
        raise RuntimeError("MAIL_FROM_EMAIL must be set in .env")

    meeting_icon  = {"video": "💻", "in-person": "🏢", "phone": "📞"}.get(meeting_type, "📅")
    meeting_label = {"video": "Video Call", "in-person": "In-Person", "phone": "Phone Call"}.get(meeting_type, meeting_type)

    subject_prefix = "Interview Rescheduled" if is_reschedule else "Interview Invitation"
    greeting_line  = (
        f"Your interview with <strong>{company_name}</strong> has been <strong>rescheduled</strong>. "
        "Please see the updated details below."
        if is_reschedule else
        f"We are pleased to invite you for an interview at <strong>{company_name}</strong> "
        f"for the position of <strong>{job_title}</strong>."
    )

    # Build meeting link block for plain text
    link_plain = ""
    if meeting_link and meeting_type == "video":
        link_plain = f"\n  Meeting Link: {meeting_link}\n"

    plain = f"""Hi {to_name},

{"Your interview has been rescheduled." if is_reschedule else "Congratulations!"} Please find the {"updated " if is_reschedule else ""}interview details below.

Interview Details:
  Position:    {job_title}
  Date:        {interview_date}
  Time:        {interview_time}
  Format:      {meeting_label}{link_plain}
  Interviewer: {interviewer_name}

{"The previous meeting link is no longer valid. Please use the new link above to join the interview." if is_reschedule and meeting_link else ""}
Please confirm your availability by replying to this email.

Best regards,
{interviewer_name}
{company_name} Recruitment Team
"""

    # Build meeting link HTML block
    if meeting_link and meeting_type == "video":
        link_row = f"""
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:120px;">🔗 Meeting Link</td>
            <td style="padding:6px 0;">
              <a href="{meeting_link}"
                 style="color:#4f46e5;font-weight:600;word-break:break-all;">{meeting_link}</a>
            </td>
          </tr>"""
        join_btn = f"""
      <div style="text-align:center;margin:20px 0;">
        <a href="{meeting_link}"
           style="display:inline-block;padding:12px 32px;background:#4f46e5;
                  color:#fff;text-decoration:none;border-radius:8px;
                  font-size:14px;font-weight:600;">
          💻 Join Interview
        </a>
      </div>
      {"<div style='background:#fffbeb;border:1px solid #fde68a;border-radius:8px;padding:12px 16px;margin-bottom:16px;'><p style='margin:0;font-size:12px;color:#92400e;'>⚠️ This is an updated meeting link. The previous link is no longer valid.</p></div>" if is_reschedule else ""}"""
    else:
        link_row  = ""
        join_btn  = ""

    html = f"""
<!DOCTYPE html>
<html>
<body style="font-family:Arial,sans-serif;background:#f9fafb;margin:0;padding:40px 0;">
  <div style="max-width:520px;margin:auto;background:#fff;border-radius:12px;
              box-shadow:0 1px 8px rgba(0,0,0,0.08);overflow:hidden;">
    <div style="background:linear-gradient(90deg,#4f46e5,#7c3aed);padding:28px 32px;text-align:center;">
      <h1 style="color:#fff;margin:0;font-size:22px;">🧞 HireGenie</h1>
      <p style="color:#c7d2fe;margin:6px 0 0;font-size:13px;">{"Interview Rescheduled" if is_reschedule else "Interview Invitation"}</p>
    </div>
    <div style="padding:32px;">
      <h2 style="font-size:18px;color:#1f2937;margin-top:0;">
        {"📅 Your interview has been rescheduled" if is_reschedule else f"Congratulations, {to_name}! 🎉"}
      </h2>
      <p style="color:#6b7280;font-size:14px;line-height:1.6;">{greeting_line}</p>

      <!-- Details Box -->
      <div style="background:#f5f3ff;border:1px solid #e0d9ff;border-radius:10px;
                  padding:20px 24px;margin:24px 0;">
        <p style="margin:0 0 12px;font-size:13px;font-weight:700;color:#4f46e5;
                  text-transform:uppercase;letter-spacing:0.05em;">{"Updated " if is_reschedule else ""}Interview Details</p>
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr>
            <td style="padding:6px 0;color:#6b7280;width:120px;">📋 Position</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{job_title}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">📅 Date</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interview_date}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">🕐 Time</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interview_time}</td>
          </tr>
          <tr>
            <td style="padding:6px 0;color:#6b7280;">{meeting_icon} Format</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{meeting_label}</td>
          </tr>{link_row}
          <tr>
            <td style="padding:6px 0;color:#6b7280;">👤 Interviewer</td>
            <td style="padding:6px 0;color:#1f2937;font-weight:600;">{interviewer_name}</td>
          </tr>
        </table>
      </div>

      {join_btn}

      <p style="color:#6b7280;font-size:13px;line-height:1.6;">
        Please reply to this email to confirm your availability.<br>
        We look forward to speaking with you!
      </p>

      <hr style="border:none;border-top:1px solid #f3f4f6;margin:24px 0;">
      <p style="color:#9ca3af;font-size:12px;">
        This invitation was sent via HireGenie Recruitment Platform.
      </p>
    </div>
  </div>
</body>
</html>"""

    _send(_build_email(from_email, from_name, to_email, to_name,
                       f"{subject_prefix} – {job_title} at {company_name}",
                       plain, html))

# ─────────────────────────────────────────────────────────────────────────────
# WEEKLY REPORT EMAIL
# ─────────────────────────────────────────────────────────────────────────────

def send_weekly_report_email(to_email: str, data: dict) -> None:
    """Send a beautifully formatted weekly recruitment report to a company."""
    import json as _json
    from datetime import date

    company_name  = data.get("company_name", "Your Company")
    week_start    = date.today().strftime("%B %d, %Y")

    # Build suggestions
    suggestions = []
    low_app_jds = data.get("low_app_jds", [])
    for jd_row in low_app_jds:
        thread_id, title, form_data, app_count = jd_row
        fd = form_data if isinstance(form_data, dict) else (_json.loads(form_data) if form_data else {})
        deadline = fd.get("deadline", "")
        from datetime import date as _date
        today_str = _date.today().isoformat()
        if deadline and deadline < today_str:
            suggestions.append(
                f"<li>📌 <strong>{title}</strong> has expired with only {app_count} application(s). "
                f"Consider reposting it with a new deadline to attract more candidates.</li>"
            )
        else:
            suggestions.append(
                f"<li>📌 <strong>{title}</strong> has only {app_count} application(s). "
                f"Consider boosting visibility by sharing it on LinkedIn or other platforms.</li>"
            )

    suggestions_html = (
        "<ul style='padding-left:18px;line-height:1.9;'>" + "".join(suggestions) + "</ul>"
        if suggestions
        else "<p style='color:#6b7280;'>Great work! All active job posts are receiving healthy interest.</p>"
    )

    interviews_conducted = data.get("interviews_conducted", 0)
    interviews_scheduled = data.get("interviews_scheduled", 0)
    new_approvals        = data.get("new_approvals_week", 0)
    active_jobs          = data.get("active_jobs", 0)
    top_jd               = data.get("top_jd")
    top_jd_apps          = data.get("top_jd_apps", 0)

    # Achievements
    achievements = []
    if new_approvals > 0:
        achievements.append(f"✅ Approved <strong>{new_approvals}</strong> candidate(s) this week.")
    if interviews_conducted > 0:
        achievements.append(f"✅ Conducted <strong>{interviews_conducted}</strong> interview(s).")
    if top_jd:
        achievements.append(f"✅ Top performing post: <strong>{top_jd}</strong> with {top_jd_apps} application(s).")
    if not achievements:
        achievements.append("✅ Your portal is set up and ready to attract top talent!")

    achievements_html = "<ul style='padding-left:18px;line-height:1.9;'>" + \
                        "".join(f"<li>{a}</li>" for a in achievements) + "</ul>"

    # Improvements
    improvements = []
    if active_jobs == 0:
        improvements.append("🔸 You have no active job postings. Create and post a JD to start receiving applications.")
    if interviews_scheduled == 0 and new_approvals > 0:
        improvements.append("🔸 You have approved candidates but no interviews scheduled. Book slots to move them forward.")
    if not improvements:
        improvements.append("🔸 Keep up the momentum — consistency is key to great hiring outcomes!")

    improvements_html = "<ul style='padding-left:18px;line-height:1.9;'>" + \
                        "".join(f"<li>{i}</li>" for i in improvements) + "</ul>"

    html = f"""
<!DOCTYPE html>
<html>
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1.0"></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:'Segoe UI',Arial,sans-serif;">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:32px 0;">
  <tr><td align="center">
    <table width="600" cellpadding="0" cellspacing="0" style="background:#ffffff;border-radius:16px;overflow:hidden;box-shadow:0 4px 24px rgba(0,0,0,0.08);">

      <!-- Header -->
      <tr>
        <td style="background:linear-gradient(135deg,#4f46e5 0%,#7c3aed 100%);padding:36px 40px;text-align:center;">
          <h1 style="margin:0;color:#ffffff;font-size:26px;font-weight:700;letter-spacing:-0.5px;">
            📊 Weekly Recruitment Report
          </h1>
          <p style="margin:8px 0 0;color:#c7d2fe;font-size:14px;">Week of {week_start} · {company_name}</p>
        </td>
      </tr>

      <!-- Stats Row -->
      <tr>
        <td style="padding:28px 40px 0;">
          <table width="100%" cellpadding="0" cellspacing="0">
            <tr>
              <td width="25%" style="text-align:center;padding:16px;background:#f5f3ff;border-radius:12px;margin:4px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#4f46e5;">{new_approvals}</p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.5px;">Approvals</p>
              </td>
              <td width="4%"></td>
              <td width="25%" style="text-align:center;padding:16px;background:#fdf4ff;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#7c3aed;">{interviews_conducted}</p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.5px;">Interviews</p>
              </td>
              <td width="4%"></td>
              <td width="25%" style="text-align:center;padding:16px;background:#f0fdf4;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#16a34a;">{active_jobs}</p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.5px;">Active Jobs</p>
              </td>
              <td width="4%"></td>
              <td width="25%" style="text-align:center;padding:16px;background:#fff7ed;border-radius:12px;">
                <p style="margin:0;font-size:28px;font-weight:700;color:#ea580c;">{interviews_scheduled}</p>
                <p style="margin:4px 0 0;font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.5px;">Scheduled</p>
              </td>
            </tr>
          </table>
        </td>
      </tr>

      <!-- Achievements -->
      <tr>
        <td style="padding:24px 40px 0;">
          <h2 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1f2937;border-left:4px solid #4f46e5;padding-left:10px;">
            🏆 This Week's Achievements
          </h2>
          <div style="font-size:14px;color:#374151;">{achievements_html}</div>
        </td>
      </tr>

      <!-- Improvements -->
      <tr>
        <td style="padding:20px 40px 0;">
          <h2 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1f2937;border-left:4px solid #f59e0b;padding-left:10px;">
            🚀 Areas to Improve
          </h2>
          <div style="font-size:14px;color:#374151;">{improvements_html}</div>
        </td>
      </tr>

      <!-- Suggestions -->
      <tr>
        <td style="padding:20px 40px 0;">
          <h2 style="margin:0 0 10px;font-size:15px;font-weight:700;color:#1f2937;border-left:4px solid #10b981;padding-left:10px;">
            💡 AI Suggestions for Your Job Posts
          </h2>
          <div style="font-size:14px;color:#374151;">{suggestions_html}</div>
        </td>
      </tr>

      <!-- CTA -->
      <tr>
        <td style="padding:28px 40px;">
          <table width="100%" cellpadding="0" cellspacing="0" style="background:linear-gradient(135deg,#ede9fe,#fae8ff);border-radius:12px;">
            <tr>
              <td style="padding:20px 24px;">
                <p style="margin:0 0 4px;font-size:14px;font-weight:700;color:#4f46e5;">Ready to take action?</p>
                <p style="margin:0;font-size:13px;color:#6b7280;">Log in to your HireGenie portal to review your pipeline, post new jobs, or schedule interviews.</p>
              </td>
            </tr>
          </table>
        </td>
      </tr>

      <!-- Footer -->
      <tr>
        <td style="background:#f9fafb;padding:20px 40px;text-align:center;border-top:1px solid #e5e7eb;">
          <p style="margin:0;font-size:12px;color:#9ca3af;">© HireGenie · AI Recruitment Portal · This report is generated automatically every week.</p>
        </td>
      </tr>

    </table>
  </td></tr>
</table>
</body>
</html>
"""

    plain = f"""
Weekly Recruitment Report – {company_name}
Week of {week_start}

STATS
- New Approvals: {new_approvals}
- Interviews Conducted: {interviews_conducted}
- Active Job Posts: {active_jobs}
- Interviews Scheduled: {interviews_scheduled}

Log in to your HireGenie portal to take action.
"""

    from_email = os.environ.get("MAIL_FROM_EMAIL")
    msg = _build_email(
        from_email=from_email,
        from_name="HireGenie Reports",
        to_email=to_email,
        to_name=company_name,
        subject=f"📊 Your Weekly Recruitment Report – {week_start}",
        plain=plain,
        html=html,
    )
    # import pdb
    # pdb.set_trace()
    _send(msg)
