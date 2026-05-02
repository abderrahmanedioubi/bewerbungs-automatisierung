"""Gmail API – create drafts and send emails."""
import base64
from email.message import EmailMessage
from pathlib import Path
from services.google_auth import get_gmail
from database.db import (
    update_application, get_today_send_count, increment_send_count
)
from config.settings import DAILY_SEND_LIMIT, APPLICANT


def create_draft(application):
    """
    Create a Gmail draft with the cover letter PDF attached.
    Returns the draft ID.
    """
    gmail = get_gmail()

    msg = EmailMessage()
    msg.set_content(application["email_body"])
    msg["From"] = APPLICANT["email"]
    msg["To"] = application.get("job_email", "") or application.get("email", "")
    msg["Subject"] = application["email_subject"]

    # Attach the PDF if it exists
    pdf_path = application.get("pdf_path", "")
    if pdf_path and Path(pdf_path).exists():
        pdf_bytes = Path(pdf_path).read_bytes()
        company = application.get("company", "Unknown")
        safe = "".join(c for c in company if c.isalnum() or c in " _-")[:50]
        filename = f"Bewerbung_Dioubi_{safe}.pdf"
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=filename,
        )

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    draft = gmail.users().drafts().create(
        userId="me",
        body={"message": {"raw": raw}},
    ).execute()

    draft_id = draft["id"]
    update_application(application["id"], gmail_draft_id=draft_id)
    return draft_id


def send_draft(draft_id):
    """Send an existing Gmail draft."""
    gmail = get_gmail()

    # Check daily limit
    if get_today_send_count() >= DAILY_SEND_LIMIT:
        raise RuntimeError(
            f"Daily send limit reached ({DAILY_SEND_LIMIT}). "
            "Try again tomorrow."
        )

    gmail.users().drafts().send(
        userId="me",
        body={"id": draft_id},
    ).execute()

    increment_send_count()


async def create_drafts_batch(applications):
    """
    Create Gmail drafts for multiple applications.
    Returns list of {app_id, success, draft_id?, error?}
    """
    results = []
    for app in applications:
        try:
            draft_id = create_draft(app)
            results.append({
                "app_id": app["id"],
                "success": True,
                "draft_id": draft_id,
            })
        except Exception as e:
            results.append({
                "app_id": app["id"],
                "success": False,
                "error": str(e),
            })
    return results


async def send_drafts_batch(applications):
    """
    Send Gmail drafts for multiple applications.
    Returns list of {app_id, success, error?}
    """
    results = []
    for app in applications:
        draft_id = app.get("gmail_draft_id")
        if not draft_id:
            results.append({
                "app_id": app["id"],
                "success": False,
                "error": "No draft ID",
            })
            continue

        try:
            send_draft(draft_id)
            update_application(
                app["id"],
                status="sent",
                sent_at=__import__("datetime").datetime.now().isoformat(),
            )
            results.append({"app_id": app["id"], "success": True})
        except RuntimeError as e:
            # Daily limit hit — stop sending
            results.append({"app_id": app["id"], "success": False, "error": str(e)})
            break
        except Exception as e:
            results.append({"app_id": app["id"], "success": False, "error": str(e)})

    return results
