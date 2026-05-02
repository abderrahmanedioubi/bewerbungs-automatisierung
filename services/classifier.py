"""Auto-classify jobs into specialty tracks using keywords + AI."""
from config.settings import SPECIALTY_MAP
from services.google_auth import get_gemini


def classify_by_keywords(title, description=""):
    """
    Fast keyword-based classification.
    Returns specialty code or None if ambiguous.
    """
    text = f"{title} {description}".lower()
    scores = {}

    for code, spec in SPECIALTY_MAP.items():
        score = sum(1 for kw in spec["keywords"] if kw in text)
        if score > 0:
            scores[code] = score

    if not scores:
        return None

    # Return the highest scoring specialty
    best = max(scores, key=scores.get)
    second = sorted(scores.values(), reverse=True)

    # If top two are very close, it's ambiguous
    if len(second) > 1 and second[0] - second[1] <= 1:
        return None  # Let AI decide

    return best


async def classify_by_ai(title, description, company=""):
    """
    Use Gemini to classify a job when keywords are ambiguous.
    Returns specialty code.
    """
    gemini = get_gemini()

    prompt = f"""Classify this German Ausbildung job posting into EXACTLY ONE category.

CATEGORIES:
- fisi = Fachinformatiker für Systemintegration (networking, servers, IT infrastructure, support)
- fiae = Fachinformatiker für Anwendungsentwicklung (software development, programming, web/app dev)
- fidp = Fachinformatiker für Daten- und Prozessanalyse (data analysis, process optimization, BI, ERP)
- kfdm = Kaufmann für Digitalisierungsmanagement (IT project management, digital transformation, IT procurement)

JOB:
Title: {title}
Company: {company}
Description: {description[:2000]}

Respond with ONLY the category code (fisi, fiae, fidp, or kfdm). Nothing else."""

    for model in ["gemini-2.5-flash", "gemini-2.5-pro"]:
        try:
            response = gemini.models.generate_content(
                model=model,
                contents=prompt,
            )
            result = response.text.strip().lower()
            if result in SPECIALTY_MAP:
                return result
        except Exception:
            continue

    # Default fallback
    return "fisi"


async def classify_job(title, description="", company=""):
    """
    Classify a job: try keywords first, fall back to AI.
    """
    result = classify_by_keywords(title, description)
    if result:
        return result
    return await classify_by_ai(title, description, company)


async def classify_jobs_batch(jobs):
    """
    Classify multiple jobs. Returns dict of {job_id: specialty_code}.
    """
    results = {}
    for job in jobs:
        specialty = await classify_job(
            job["title"],
            job.get("description", ""),
            job.get("company", ""),
        )
        results[job["id"]] = specialty
    return results
