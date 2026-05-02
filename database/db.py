import sqlite3
import json
from datetime import datetime
from config.settings import DB_PATH


def get_db():
    """Get a database connection."""
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    """Initialize the database schema."""
    conn = get_db()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS jobs (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            source      TEXT NOT NULL DEFAULT 'manual',
            url         TEXT,
            company     TEXT NOT NULL,
            title       TEXT NOT NULL,
            location    TEXT DEFAULT '',
            description TEXT DEFAULT '',
            contact     TEXT DEFAULT '',
            email       TEXT DEFAULT '',
            specialty   TEXT DEFAULT '',
            status      TEXT NOT NULL DEFAULT 'new',
            created_at  TEXT NOT NULL DEFAULT (datetime('now')),
            updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
            UNIQUE(company, title)
        );

        CREATE TABLE IF NOT EXISTS applications (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id          INTEGER NOT NULL REFERENCES jobs(id),
            specialty       TEXT NOT NULL,
            cover_letter    TEXT NOT NULL,
            email_subject   TEXT NOT NULL,
            email_body      TEXT NOT NULL,
            pdf_path        TEXT DEFAULT '',
            gmail_draft_id  TEXT DEFAULT '',
            status          TEXT NOT NULL DEFAULT 'generated',
            created_at      TEXT NOT NULL DEFAULT (datetime('now')),
            sent_at         TEXT,
            UNIQUE(job_id)
        );

        CREATE TABLE IF NOT EXISTS send_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            date        TEXT NOT NULL,
            count       INTEGER NOT NULL DEFAULT 0,
            UNIQUE(date)
        );

        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status);
        CREATE INDEX IF NOT EXISTS idx_jobs_specialty ON jobs(specialty);
        CREATE INDEX IF NOT EXISTS idx_applications_status ON applications(status);
    """)
    conn.commit()
    conn.close()


# ── Job CRUD ──────────────────────────────────────────

def insert_job(source, url, company, title, location="", description="",
               contact="", email="", specialty=""):
    """Insert a job, ignoring duplicates. Returns job id or None."""
    conn = get_db()
    try:
        cur = conn.execute(
            """INSERT OR IGNORE INTO jobs
               (source, url, company, title, location, description, contact, email, specialty)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (source, url, company, title, location, description, contact, email, specialty)
        )
        conn.commit()
        return cur.lastrowid if cur.rowcount > 0 else None
    finally:
        conn.close()


def get_jobs(status=None, specialty=None):
    """Get jobs with optional filters."""
    conn = get_db()
    query = "SELECT * FROM jobs WHERE 1=1"
    params = []
    if status:
        query += " AND status = ?"
        params.append(status)
    if specialty:
        query += " AND specialty = ?"
        params.append(specialty)
    query += " ORDER BY created_at DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_job(job_id):
    """Get a single job by ID."""
    conn = get_db()
    row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def update_job(job_id, **fields):
    """Update a job's fields."""
    conn = get_db()
    fields["updated_at"] = datetime.now().isoformat()
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [job_id]
    conn.execute(f"UPDATE jobs SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()


def bulk_update_status(job_ids, status):
    """Update status for multiple jobs."""
    conn = get_db()
    placeholders = ",".join("?" * len(job_ids))
    now = datetime.now().isoformat()
    conn.execute(
        f"UPDATE jobs SET status = ?, updated_at = ? WHERE id IN ({placeholders})",
        [status, now] + list(job_ids)
    )
    conn.commit()
    conn.close()


def delete_job(job_id):
    """Delete a job and its application."""
    conn = get_db()
    conn.execute("DELETE FROM applications WHERE job_id = ?", (job_id,))
    conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
    conn.commit()
    conn.close()


# ── Application CRUD ──────────────────────────────────

def insert_application(job_id, specialty, cover_letter, email_subject, email_body,
                       pdf_path="", gmail_draft_id=""):
    """Insert or replace an application."""
    conn = get_db()
    conn.execute(
        """INSERT OR REPLACE INTO applications
           (job_id, specialty, cover_letter, email_subject, email_body, pdf_path, gmail_draft_id)
           VALUES (?, ?, ?, ?, ?, ?, ?)""",
        (job_id, specialty, cover_letter, email_subject, email_body, pdf_path, gmail_draft_id)
    )
    conn.commit()
    conn.close()


def get_applications(status=None):
    """Get applications with optional status filter, joined with job data."""
    conn = get_db()
    query = """
        SELECT a.*, j.company, j.title, j.url, j.location, j.email as job_email, j.description, j.contact
        FROM applications a
        JOIN jobs j ON a.job_id = j.id
        WHERE 1=1
    """
    params = []
    if status:
        query += " AND a.status = ?"
        params.append(status)
    query += " ORDER BY a.created_at DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_application(app_id):
    """Get a single application by ID."""
    conn = get_db()
    row = conn.execute(
        """SELECT a.*, j.company, j.title, j.url, j.location, j.email as job_email, j.description, j.contact
           FROM applications a JOIN jobs j ON a.job_id = j.id
           WHERE a.id = ?""", (app_id,)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_application(app_id, **fields):
    """Update an application's fields."""
    conn = get_db()
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [app_id]
    conn.execute(f"UPDATE applications SET {set_clause} WHERE id = ?", values)
    conn.commit()
    conn.close()


# ── Send Log ──────────────────────────────────────────

def get_today_send_count():
    """Get count of emails sent today."""
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    row = conn.execute("SELECT count FROM send_log WHERE date = ?", (today,)).fetchone()
    conn.close()
    return row["count"] if row else 0


def increment_send_count(amount=1):
    """Increment today's send count."""
    conn = get_db()
    today = datetime.now().strftime("%Y-%m-%d")
    conn.execute(
        """INSERT INTO send_log (date, count) VALUES (?, ?)
           ON CONFLICT(date) DO UPDATE SET count = count + ?""",
        (today, amount, amount)
    )
    conn.commit()
    conn.close()


# ── Stats ─────────────────────────────────────────────

def get_stats():
    """Get dashboard statistics."""
    conn = get_db()
    stats = {}
    for status in ["new", "approved", "skipped", "generated", "sent"]:
        row = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE status = ?", (status,)).fetchone()
        stats[f"jobs_{status}"] = row["c"]
    row = conn.execute("SELECT COUNT(*) as c FROM jobs").fetchone()
    stats["jobs_total"] = row["c"]
    row = conn.execute(
        "SELECT COUNT(*) as c FROM applications WHERE status = 'generated'"
    ).fetchone()
    stats["drafts_ready"] = row["c"]
    stats["sent_today"] = get_today_send_count()
    conn.close()
    return stats


# ── Analytics ─────────────────────────────────────────

def get_analytics():
    """Get detailed analytics for the dashboard."""
    conn = get_db()
    analytics = {}

    # Sent per day (last 30 days)
    rows = conn.execute("""
        SELECT DATE(sent_at) as day, COUNT(*) as count
        FROM applications
        WHERE status = 'sent' AND sent_at IS NOT NULL
          AND sent_at >= datetime('now', '-30 days')
        GROUP BY DATE(sent_at)
        ORDER BY day
    """).fetchall()
    analytics["sent_per_day"] = [{"day": r["day"], "count": r["count"]} for r in rows]

    # Sent per week (last 12 weeks)
    rows = conn.execute("""
        SELECT strftime('%Y-W%W', sent_at) as week, COUNT(*) as count
        FROM applications
        WHERE status = 'sent' AND sent_at IS NOT NULL
          AND sent_at >= datetime('now', '-84 days')
        GROUP BY strftime('%Y-W%W', sent_at)
        ORDER BY week
    """).fetchall()
    analytics["sent_per_week"] = [{"week": r["week"], "count": r["count"]} for r in rows]

    # Specialty breakdown
    rows = conn.execute("""
        SELECT specialty, COUNT(*) as count
        FROM applications
        GROUP BY specialty
        ORDER BY count DESC
    """).fetchall()
    analytics["by_specialty"] = [{"specialty": r["specialty"] or "unknown", "count": r["count"]} for r in rows]

    # Pipeline funnel
    row = conn.execute("SELECT COUNT(*) as c FROM jobs").fetchone()
    analytics["total_scraped"] = row["c"]
    row = conn.execute("SELECT COUNT(*) as c FROM jobs WHERE status='approved'").fetchone()
    analytics["total_approved"] = row["c"]
    row = conn.execute("SELECT COUNT(*) as c FROM applications WHERE status='generated'").fetchone()
    analytics["total_generated"] = row["c"]
    row = conn.execute("SELECT COUNT(*) as c FROM applications WHERE status='sent'").fetchone()
    analytics["total_sent"] = row["c"]

    # Total all-time sent
    analytics["all_time_sent"] = analytics["total_sent"]

    conn.close()
    return analytics


# ── Search ────────────────────────────────────────────

def search_jobs(query, status=None):
    """Search jobs by company name or title."""
    conn = get_db()
    sql = """
        SELECT * FROM jobs
        WHERE (LOWER(company) LIKE ? OR LOWER(title) LIKE ? OR LOWER(location) LIKE ?)
    """
    params = [f"%{query.lower()}%"] * 3
    if status:
        sql += " AND status = ?"
        params.append(status)
    sql += " ORDER BY created_at DESC"
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


# ── Duplicate Detection ───────────────────────────────

def find_similar_jobs(job_id):
    """Find jobs from the same company with similar titles."""
    conn = get_db()
    job = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not job:
        conn.close()
        return []

    company = job["company"]
    # Find other jobs from same company (exact or partial match)
    rows = conn.execute("""
        SELECT * FROM jobs
        WHERE id != ? AND (
            LOWER(company) = LOWER(?)
            OR LOWER(company) LIKE ?
            OR LOWER(?) LIKE '%' || LOWER(company) || '%'
        )
        ORDER BY created_at DESC
    """, (job_id, company, f"%{company.lower()}%", company.lower())).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def find_all_duplicates():
    """Find all groups of potentially duplicate jobs."""
    conn = get_db()
    # Get all jobs grouped by normalized company name
    rows = conn.execute("""
        SELECT LOWER(TRIM(company)) as norm_company, GROUP_CONCAT(id) as ids, COUNT(*) as cnt
        FROM jobs
        GROUP BY LOWER(TRIM(company))
        HAVING COUNT(*) > 1
        ORDER BY cnt DESC
    """).fetchall()

    duplicates = []
    for row in rows:
        ids = [int(i) for i in row["ids"].split(",")]
        jobs = []
        for jid in ids:
            j = conn.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
            if j:
                jobs.append(dict(j))
        duplicates.append({
            "company": row["norm_company"],
            "count": row["cnt"],
            "jobs": jobs,
        })

    conn.close()
    return duplicates
