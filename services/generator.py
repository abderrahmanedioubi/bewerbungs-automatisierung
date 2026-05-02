"""AI-powered cover letter and email generation using Gemini."""
import re
import json
from config.settings import SPECIALTY_MAP, TEMPLATES_DIR, APPLICANT, GEMINI_MODELS
from services.google_auth import get_gemini
from database.db import get_job, insert_application, update_job


def clean_gender_tags(text):
    """Remove gender markers like (m/w/d), (w/m/d), (m/f/d), (all genders), (gn) etc."""
    # Matches patterns like (m/w/d), (w/m/d), (m/f/d), (m/f/x), (d/m/w), etc.
    text = re.sub(r'\s*\(\s*[mwfdx]/[mwfdx]/[mwfdx]\s*\)', '', text, flags=re.IGNORECASE)
    # Matches (m/w), (m/f), (w/m)
    text = re.sub(r'\s*\(\s*[mwfd]/[mwfd]\s*\)', '', text, flags=re.IGNORECASE)
    # Matches (all genders), (gn), (all gender), (alle Geschlechter)
    text = re.sub(r'\s*\(\s*(?:all\s*genders?|gn|alle\s*geschlechter)\s*\)', '', text, flags=re.IGNORECASE)
    # Matches standalone m/w/d or w/m/d at end of string without parens
    text = re.sub(r'\s*-?\s*[mwfdx]/[mwfdx]/[mwfdx]\s*$', '', text, flags=re.IGNORECASE)
    return text.strip()


def load_template(specialty_code):
    """Load the cover letter template for a specialty."""
    spec = SPECIALTY_MAP[specialty_code]
    path = TEMPLATES_DIR / spec["template_file"]
    return path.read_text(encoding="utf-8")


def load_email_template():
    """Load the email body template."""
    path = TEMPLATES_DIR / "email.txt"
    return path.read_text(encoding="utf-8")


async def generate_for_job(job, specialty_code=None):
    """
    Generate a cover letter and email for a single job.
    Uses Gemini to extract company info and generate custom sentences.
    Returns (cover_letter, email_subject, email_body) or None on failure.
    """
    if not specialty_code:
        specialty_code = job.get("specialty") or "fisi"

    spec = SPECIALTY_MAP[specialty_code]
    gemini = get_gemini()

    # Build the AI prompt — ask for structured JSON output
    prompt = f"""You are helping write a German Ausbildung job application.

TASK: Analyze this job posting and return a JSON object with:
1. "contact" - The contact person's name (e.g., "Herr Müller", "Frau Schmidt"). If unknown, use "Damen und Herren"
2. "email" - The recruiter/HR email if found, otherwise ""
3. "company" - The exact company name
4. "job_title" - The exact job title from the posting
5. "location" - The city/location
6. "reference" - Any reference number (Referenznummer/Kennziffer), otherwise ""
7. "custom_sentences" - Write 1-2 sentences IN GERMAN (B2 level) that connect the applicant's skills to THIS SPECIFIC company/role. Mention something specific about the company or the role from the ad. Keep it natural and genuine, not generic.

JOB POSTING:
Company: {job.get('company', 'Unknown')}
Title: {job.get('title', 'Unknown')}
URL: {job.get('url', '')}
Description: {job.get('description', '')[:3500]}

APPLICANT SPECIALTY: {spec['title']}

Respond with ONLY valid JSON. No markdown, no explanation."""

    extracted = None
    for model in GEMINI_MODELS:
        try:
            response = gemini.models.generate_content(
                model=model,
                contents=prompt,
                config={"response_mime_type": "application/json"},
            )
            extracted = json.loads(response.text)
            break
        except Exception as e:
            print(f"[generator] Model {model} failed: {e}")
            continue

    if not extracted:
        # Fallback: use whatever we have from the job record
        extracted = {
            "contact": "Damen und Herren",
            "email": job.get("email", ""),
            "company": job.get("company", ""),
            "job_title": job.get("title", spec["title"]),
            "location": job.get("location", ""),
            "reference": "",
            "custom_sentences": "",
        }

    # ── Build the greeting ─────────────────────────────
    template = load_template(specialty_code)
    contact_raw = extracted.get("contact", "Damen und Herren")
    company_name = extracted.get("company", job.get("company", ""))

    # Determine the correct German salutation form
    contact_lower = contact_raw.lower().strip()
    if contact_lower.startswith("herr"):
        # Male: "Sehr geehrter Herr Müller"
        greeting = f"Sehr geehrter {contact_raw}"
    elif contact_lower.startswith("frau"):
        # Female: "Sehr geehrte Frau Schmidt"
        greeting = f"Sehr geehrte {contact_raw}"
    else:
        # Unknown / generic: "Sehr geehrte Damen und Herren"
        greeting = "Sehr geehrte Damen und Herren"

    cover_letter = template.format(
        greeting=greeting,
        company=company_name,
        custom_sentences=extracted.get("custom_sentences", ""),
    )

    # Add the subject header at the top
    ref_part = ""
    ref = extracted.get("reference", "")
    if ref:
        ref_part = f" – Referenznummer: {ref}"

    job_title = clean_gender_tags(extracted.get("job_title", spec["title"]))
    subject_line = f"Bewerbung um einen Ausbildungsplatz als {job_title}{ref_part}"

    cover_letter = f"Betreff: {subject_line}\n\n{cover_letter}"

    # ── Build the email ────────────────────────────────
    email_template = load_email_template()
    email_body = email_template.format(
        greeting=greeting,
        job_title=job_title,
    )
    email_subject = f"Bewerbung als {job_title} – Abderrahmane Dioubi"

    # ── Update the job record with extracted info ──────
    updates = {}
    if extracted.get("email") and not job.get("email"):
        updates["email"] = extracted["email"]
    if extracted.get("contact") and not job.get("contact"):
        updates["contact"] = extracted["contact"]
    if extracted.get("location") and not job.get("location"):
        updates["location"] = extracted["location"]
    if updates:
        update_job(job["id"], **updates)

    return cover_letter, email_subject, email_body


async def generate_batch(job_ids):
    """
    Generate applications for multiple jobs.
    Returns list of results: {job_id, success, error?}
    """
    results = []
    for job_id in job_ids:
        job = get_job(job_id)
        if not job:
            results.append({"job_id": job_id, "success": False, "error": "Job not found"})
            continue

        specialty = job.get("specialty")
        if not specialty:
            from services.classifier import classify_job
            specialty = await classify_job(job) or "fisi"
            from database.db import update_job
            update_job(job_id, specialty=specialty)

        try:
            result = await generate_for_job(job, specialty)
            if result:
                cover, subject, body = result
                insert_application(
                    job_id=job_id,
                    specialty=specialty,
                    cover_letter=cover,
                    email_subject=subject,
                    email_body=body,
                )
                update_job(job_id, status="generated")
                results.append({"job_id": job_id, "success": True})
            else:
                results.append({"job_id": job_id, "success": False, "error": "Generation failed"})
        except Exception as e:
            results.append({"job_id": job_id, "success": False, "error": str(e)})

    return results
