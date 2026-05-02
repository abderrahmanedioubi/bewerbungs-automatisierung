"""PDF assembly – Anschreiben + CV + Anlagen merged into one file."""
import io
from pathlib import Path
from pypdf import PdfWriter, PdfReader
from config.settings import ASSETS_DIR, OUTPUT_DIR, COVER_LETTERS_DIR, SPECIALTY_MAP
from services.google_auth import get_drive, get_docs
from database.db import update_application

# The Google Doc template ID for the cover letter
from config.settings import TEMPLATE_DOC_ID


def build_pdf(application, cover_letter_text):
    """
    Build the final PDF for an application:
    1. Create a Google Doc from template, inject cover letter text
    2. Export as PDF
    3. Save isolated cover letter to cover_letters/
    4. Merge: Anschreiben + CV (specialty-specific) + Anlagen.pdf
    Returns the output path.
    """
    drive = get_drive()
    docs = get_docs()
    specialty = application["specialty"]
    company = application.get("company", "Unknown").replace("/", "-").replace("\\", "-")

    # ── 1. Create cover letter PDF via Google Docs ─────
    copy_meta = {"name": f"Bewerbung_{company}"}
    copy_file = drive.files().copy(fileId=TEMPLATE_DOC_ID, body=copy_meta).execute()
    copy_id = copy_file["id"]

    try:
        # Get exact title from specialty map
        spec = SPECIALTY_MAP.get(specialty, {})
        job_title = spec.get("title", "Fachinformatiker für Systemintegration")

        # Replace placeholders in the template
        reqs = [
            {
                "replaceAllText": {
                    "containsText": {"text": "{{Body}}", "matchCase": True},
                    "replaceText": cover_letter_text,
                }
            },
            {
                "replaceAllText": {
                    "containsText": {"text": "ANGEHENDER FACHINFORMATIKER", "matchCase": False},
                    "replaceText": f"ANGEHENDER {job_title.upper()}",
                }
            }
        ]
        docs.documents().batchUpdate(documentId=copy_id, body={"requests": reqs}).execute()

        # Export as PDF
        pdf_content = drive.files().export_media(
            fileId=copy_id, mimeType="application/pdf"
        ).execute()
    finally:
        # Always clean up the temp doc
        try:
            drive.files().delete(fileId=copy_id).execute()
        except Exception:
            pass

    # ── 2. Save isolated cover letter ─────────────────
    safe_company = "".join(c for c in company if c.isalnum() or c in " _-")[:50]

    cover_only_filename = f"Anschreiben_Dioubi_{safe_company}.pdf"
    cover_only_path = COVER_LETTERS_DIR / cover_only_filename
    with open(cover_only_path, "wb") as f:
        f.write(pdf_content)

    # ── 3. Merge PDFs ──────────────────────────────────
    merger = PdfWriter()

    # Add the cover letter
    merger.append(io.BytesIO(pdf_content))

    # Add the specialty-specific CV
    spec = SPECIALTY_MAP.get(specialty, {})
    cv_filename = spec.get("cv_file", "")
    cv_path = ASSETS_DIR / cv_filename
    if cv_path.exists():
        merger.append(str(cv_path))

    # Add Anlagen (static documents)
    anlagen_path = ASSETS_DIR / "Anlagen.pdf"
    if anlagen_path.exists():
        merger.append(str(anlagen_path))

    # ── 4. Write merged output ─────────────────────────
    filename = f"Bewerbung_Dioubi_{safe_company}.pdf"
    output_path = OUTPUT_DIR / filename

    with open(output_path, "wb") as f:
        merger.write(f)

    return str(output_path), filename


async def build_pdfs_batch(applications):
    """
    Build PDFs for multiple applications.
    Returns list of {app_id, success, path?, error?}
    """
    results = []
    for app in applications:
        try:
            path, filename = build_pdf(app, app["cover_letter"])
            update_application(app["id"], pdf_path=path)
            results.append({
                "app_id": app["id"],
                "success": True,
                "path": path,
                "filename": filename,
            })
        except Exception as e:
            results.append({
                "app_id": app["id"],
                "success": False,
                "error": str(e),
            })
    return results
