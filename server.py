"""Dioubi Cannon — FastAPI Backend Server."""
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from typing import Optional
from database.db import (
    init_db, get_jobs, get_job, update_job, bulk_update_status,
    delete_job, get_applications, get_application, update_application,
    get_stats, insert_job, get_analytics, search_jobs, find_all_duplicates,
)
from services.scraper import (
    scrape_ausbildung_de, scrape_job_page, enrich_job_descriptions,
    add_quick_link, extract_emails_batch,
)
from services.classifier import classify_job, classify_jobs_batch
from services.generator import generate_batch
from services.pdf_builder import build_pdfs_batch
from services.gmail_service import create_drafts_batch, send_drafts_batch
from services.sheets import log_batch_to_sheet
from config.settings import SPECIALTY_MAP, BASE_DIR


# ── Scheduled Harvest Background Task ─────────────────
scheduler_task = None
scheduler_running = False
scheduler_interval_hours = 24  # default: once per day


async def harvest_scheduler():
    """Background task that runs harvest on a schedule."""
    global scheduler_running
    while scheduler_running:
        try:
            print(f"[scheduler] Auto-harvest starting...")
            count = await scrape_ausbildung_de(max_pages=5)
            print(f"[scheduler] Auto-harvest found {count} new jobs")
        except Exception as e:
            print(f"[scheduler] Harvest error: {e}")
        await asyncio.sleep(scheduler_interval_hours * 3600)


@asynccontextmanager
async def lifespan(app):
    # Startup
    init_db()
    yield
    # Shutdown — stop scheduler if running
    global scheduler_running, scheduler_task
    scheduler_running = False
    if scheduler_task:
        scheduler_task.cancel()

# ── Init ──────────────────────────────────────────────
app = FastAPI(title="Dioubi Cannon", version="1.0.0")

# Serve the frontend
FRONTEND_DIR = BASE_DIR / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/")
async def root():
    return FileResponse(str(FRONTEND_DIR / "index.html"))


# ── Stats ─────────────────────────────────────────────
@app.get("/api/stats")
async def api_stats():
    return get_stats()


# ── Jobs ──────────────────────────────────────────────
@app.get("/api/jobs")
async def api_get_jobs(status: Optional[str] = None, specialty: Optional[str] = None):
    return get_jobs(status=status, specialty=specialty)


@app.get("/api/jobs/{job_id}")
async def api_get_job(job_id: int):
    job = get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    return job


class JobUpdate(BaseModel):
    status: Optional[str] = None
    specialty: Optional[str] = None
    company: Optional[str] = None
    title: Optional[str] = None
    email: Optional[str] = None
    contact: Optional[str] = None


@app.patch("/api/jobs/{job_id}")
async def api_update_job(job_id: int, body: JobUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(400, "No fields to update")
    update_job(job_id, **fields)
    return {"success": True}


@app.delete("/api/jobs/{job_id}")
async def api_delete_job(job_id: int):
    delete_job(job_id)
    return {"success": True}


class BulkAction(BaseModel):
    job_ids: list[int]
    action: str  # "approve", "skip", "delete"
    specialty: Optional[str] = None


@app.post("/api/jobs/bulk")
async def api_bulk_action(body: BulkAction):
    if body.action == "approve":
        bulk_update_status(body.job_ids, "approved")
    elif body.action == "skip":
        bulk_update_status(body.job_ids, "skipped")
    elif body.action == "delete":
        for jid in body.job_ids:
            delete_job(jid)
    return {"success": True, "count": len(body.job_ids)}


# ── Manual Job Entry ──────────────────────────────────
class ManualJob(BaseModel):
    url: Optional[str] = ""
    company: str
    title: str
    description: Optional[str] = ""
    location: Optional[str] = ""
    specialty: Optional[str] = ""
    email: Optional[str] = ""
    contact: Optional[str] = ""


@app.post("/api/jobs/manual")
async def api_add_manual(body: ManualJob):
    # Scrape description if URL provided and no description
    desc = body.description
    if body.url and not desc:
        scraped = await scrape_job_page(body.url)
        if scraped:
            desc = scraped

    job_id = insert_job(
        source="manual",
        url=body.url or "",
        company=body.company,
        title=body.title,
        description=desc or "",
        location=body.location or "",
        specialty=body.specialty or "",
        email=body.email or "",
        contact=body.contact or "",
    )
    if not job_id:
        raise HTTPException(409, "Job already exists (duplicate company+title)")
    return {"success": True, "job_id": job_id}


class QuickLink(BaseModel):
    url: str


@app.post("/api/jobs/quick-link")
async def api_add_quick_link(body: QuickLink):
    job_id = await add_quick_link(body.url)
    if not job_id:
        raise HTTPException(400, "Failed to scrape details or job already exists")
    return {"success": True, "job_id": job_id}


# ── Harvest (Scraping) ───────────────────────────────
@app.post("/api/harvest")
async def api_harvest():
    count = await scrape_ausbildung_de(max_pages=5)
    return {"success": True, "new_jobs": count}


@app.post("/api/enrich")
async def api_enrich():
    """Scrape full descriptions for jobs that don't have one."""
    jobs = get_jobs(status="new") + get_jobs(status="approved")
    jobs_without_desc = [j for j in jobs if not j.get("description")]
    count = await enrich_job_descriptions(jobs_without_desc)
    return {"success": True, "enriched": count}


# ── Classify ──────────────────────────────────────────
@app.post("/api/classify")
async def api_classify():
    """Auto-classify all unclassified jobs."""
    jobs = get_jobs()
    unclassified = [j for j in jobs if not j.get("specialty")]
    if not unclassified:
        return {"success": True, "classified": 0}

    results = await classify_jobs_batch(unclassified)
    for job_id, specialty in results.items():
        update_job(job_id, specialty=specialty)

    return {"success": True, "classified": len(results)}


# ── Generate ──────────────────────────────────────────
@app.post("/api/generate")
async def api_generate():
    """Generate cover letters + emails for all approved jobs."""
    jobs = get_jobs(status="approved")
    if not jobs:
        return {"success": True, "results": [], "message": "No approved jobs"}

    job_ids = [j["id"] for j in jobs]
    results = await generate_batch(job_ids)
    return {"success": True, "results": results}


class GenerateSingle(BaseModel):
    job_id: int


@app.post("/api/generate/single")
async def api_generate_single(body: GenerateSingle):
    results = await generate_batch([body.job_id])
    return {"success": True, "results": results}


# ── Applications ──────────────────────────────────────
@app.get("/api/applications")
async def api_get_applications(status: Optional[str] = None):
    return get_applications(status=status)


@app.get("/api/applications/{app_id}")
async def api_get_application(app_id: int):
    app = get_application(app_id)
    if not app:
        raise HTTPException(404, "Application not found")
    return app


class AppUpdate(BaseModel):
    cover_letter: Optional[str] = None
    email_body: Optional[str] = None
    email_subject: Optional[str] = None
    job_email: Optional[str] = None
    status: Optional[str] = None


@app.patch("/api/applications/{app_id}")
async def api_update_application(app_id: int, body: AppUpdate):
    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        raise HTTPException(400, "No fields to update")

    # If job_email provided, update the job table first
    if "job_email" in fields:
        job_email = fields.pop("job_email")
        app = get_application(app_id)
        if app:
            update_job(app["job_id"], email=job_email)

    if fields:
        update_application(app_id, **fields)
    return {"success": True}


# ── Build PDFs ────────────────────────────────────────
@app.post("/api/build-pdfs")
async def api_build_pdfs():
    """Build PDFs for all generated applications that don't have one yet."""
    apps = get_applications(status="generated")
    apps_without_pdf = [a for a in apps if not a.get("pdf_path")]
    if not apps_without_pdf:
        return {"success": True, "built": 0}
    results = await build_pdfs_batch(apps_without_pdf)
    return {"success": True, "results": results}


# ── Create Drafts ─────────────────────────────────────
@app.post("/api/create-drafts")
async def api_create_drafts():
    """Create Gmail drafts for all generated apps with PDFs."""
    apps = get_applications(status="generated")
    apps_ready = [a for a in apps if a.get("pdf_path") and not a.get("gmail_draft_id")]
    if not apps_ready:
        return {"success": True, "created": 0}
    results = await create_drafts_batch(apps_ready)
    return {"success": True, "results": results}


# ── Send ──────────────────────────────────────────────
@app.post("/api/send")
async def api_send():
    """Send all drafted applications."""
    apps = get_applications(status="generated")
    apps_ready = [a for a in apps if a.get("gmail_draft_id")]
    if not apps_ready:
        return {"success": True, "sent": 0}

    results = await send_drafts_batch(apps_ready)
    sent = [r for r in results if r["success"]]

    # Log to sheet
    if sent:
        sent_apps = [a for a in apps_ready if a["id"] in {r["app_id"] for r in sent}]
        await log_batch_to_sheet(sent_apps)

    return {"success": True, "results": results}


# ── Specialties Info ──────────────────────────────────
@app.get("/api/specialties")
async def api_specialties():
    return {k: {"code": v["code"], "title": v["title"], "short": v["short"]}
            for k, v in SPECIALTY_MAP.items()}


# ── Regenerate Single Application ─────────────────────
@app.post("/api/applications/{app_id}/regenerate")
async def api_regenerate(app_id: int):
    """Regenerate cover letter + email for a single application."""
    app = get_application(app_id)
    if not app:
        raise HTTPException(404, "Application not found")

    job_id = app["job_id"]

    # Delete old application so INSERT OR REPLACE creates a fresh one
    from database.db import get_db
    conn = get_db()
    conn.execute("DELETE FROM applications WHERE id = ?", (app_id,))
    conn.commit()
    conn.close()

    # Reset job status so generate_batch picks it up
    update_job(job_id, status="approved")

    results = await generate_batch([job_id])

    # Find the newly created application for this job
    new_app = None
    conn = get_db()
    row = conn.execute(
        """SELECT a.*, j.company, j.title, j.url, j.location, j.email as job_email, j.description, j.contact
           FROM applications a JOIN jobs j ON a.job_id = j.id
           WHERE a.job_id = ?""", (job_id,)
    ).fetchone()
    conn.close()
    if row:
        new_app = dict(row)

    return {"success": True, "results": results, "new_app": new_app}


# ── Send Single Application ──────────────────────────
@app.post("/api/applications/{app_id}/send")
async def api_send_single(app_id: int):
    """Send a single application (build PDF + create draft + send if ready)."""
    app = get_application(app_id)
    if not app:
        raise HTTPException(404, "Application not found")

    # Step 1: Build PDF if missing
    if not app.get("pdf_path") or not Path(app["pdf_path"]).exists():
        from services.pdf_builder import build_pdf
        try:
            path, filename = build_pdf(app, app["cover_letter"])
            update_application(app_id, pdf_path=path)
            app["pdf_path"] = path
        except Exception as e:
            raise HTTPException(500, f"PDF build failed: {e}")

    # Step 2: Create draft if missing
    if not app.get("gmail_draft_id"):
        from services.gmail_service import create_draft
        try:
            # Refresh app data with pdf_path
            app = get_application(app_id)
            draft_id = create_draft(app)
            app["gmail_draft_id"] = draft_id
        except Exception as e:
            raise HTTPException(500, f"Draft creation failed: {e}")

    # Step 3: Send the draft
    from services.gmail_service import send_draft
    try:
        send_draft(app["gmail_draft_id"])
        update_application(
            app_id,
            status="sent",
            sent_at=__import__("datetime").datetime.now().isoformat(),
        )
        update_job(app["job_id"], status="sent")

        # Log to Google Sheet
        sent_app = get_application(app_id)
        if sent_app:
            from services.sheets import log_to_sheet
            await log_to_sheet(sent_app)

        return {"success": True, "message": f"Application to {app.get('company', 'Unknown')} sent!"}
    except Exception as e:
        raise HTTPException(500, f"Send failed: {e}")


# ── Analytics ─────────────────────────────────────────
@app.get("/api/analytics")
async def api_analytics():
    return get_analytics()


# ── Search ────────────────────────────────────────────
@app.get("/api/jobs/search")
async def api_search_jobs(q: str, status: Optional[str] = None):
    if not q or len(q) < 2:
        raise HTTPException(400, "Query must be at least 2 characters")
    return search_jobs(q, status=status)


# ── Extract Emails ────────────────────────────────────
@app.post("/api/extract-emails")
async def api_extract_emails():
    """Scan job pages for recruiter email addresses."""
    jobs = get_jobs()
    jobs_without_email = [j for j in jobs if not j.get('email') and j.get('url')]
    if not jobs_without_email:
        return {"success": True, "found": 0}
    found = await extract_emails_batch(jobs_without_email)
    return {"success": True, "found": found}


# ── Duplicates ────────────────────────────────────────
@app.get("/api/duplicates")
async def api_duplicates():
    return find_all_duplicates()


# ── Scheduled Harvest ─────────────────────────────────
class ScheduleConfig(BaseModel):
    enabled: bool
    interval_hours: Optional[int] = 24


@app.post("/api/schedule")
async def api_set_schedule(body: ScheduleConfig):
    global scheduler_task, scheduler_running, scheduler_interval_hours

    if body.interval_hours:
        scheduler_interval_hours = body.interval_hours

    if body.enabled and not scheduler_running:
        scheduler_running = True
        scheduler_task = asyncio.create_task(harvest_scheduler())
        return {"success": True, "status": "started", "interval_hours": scheduler_interval_hours}
    elif not body.enabled and scheduler_running:
        scheduler_running = False
        if scheduler_task:
            scheduler_task.cancel()
            scheduler_task = None
        return {"success": True, "status": "stopped"}
    else:
        return {"success": True, "status": "running" if scheduler_running else "stopped"}


@app.get("/api/schedule")
async def api_get_schedule():
    return {
        "enabled": scheduler_running,
        "interval_hours": scheduler_interval_hours,
    }
