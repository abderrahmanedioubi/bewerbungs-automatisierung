# Architecture — Dioubi Cannon

## System Overview

Dioubi Cannon is a **local-first** automation pipeline. Everything runs on your machine — there is no cloud backend or hosted server. The FastAPI server is a localhost process that serves both the dashboard UI and the REST API.

```
┌──────────────────────────────────────────────┐
│                 Your Browser                 │
│         http://localhost:8000                │
└───────────────────┬──────────────────────────┘
                    │ HTTP (REST API)
┌───────────────────▼──────────────────────────┐
│           FastAPI Server (server.py)         │
│                 Uvicorn                      │
└──┬──────────┬──────────┬──────────┬──────────┘
   │          │          │          │
   ▼          ▼          ▼          ▼
Scraper   Classifier  Generator  PDF Builder
(httpx +  (Keyword +  (Gemini    (Google Docs
BeautifulSoup) Gemini AI)  API)    + pypdf)
   │          │          │          │
   └──────────┴────┬─────┴──────────┘
                   │
        ┌──────────▼──────────┐
        │   SQLite Database   │
        │     cannon.db       │
        │  (WAL, indexed)     │
        └─────────────────────┘
                   │
        ┌──────────▼──────────┐
        │   Google Services   │
        │  Gmail · Drive      │
        │  Docs · Sheets      │
        └─────────────────────┘
```

---

## Pipeline Flow

The application follows a strict **5-stage pipeline**:

```
  Harvest → Triage → Classify → Generate → Fire
```

### Stage 1: Harvest
**File:** `services/scraper.py`

Scrapes `ausbildung.de` across 6 search queries for IT Ausbildung listings. Each job is filtered by an allowlist of IT keywords and a denylist of irrelevant categories (Bachelor degrees, Handwerk, etc.) before being inserted into the database.

- Async scraping with `httpx`
- HTML parsing with `BeautifulSoup4`
- Duplicate detection via `UNIQUE(company, title)` constraint
- Also supports manual entry and "quick link" auto-scraping

### Stage 2: Triage
**Frontend panel:** `frontend/index.html → app.js`

The operator reviews each job card in the dashboard, assigning it to one of four specialty tracks or skipping it. Supports bulk approve/skip/delete.

### Stage 3: Classify
**File:** `services/classifier.py`

Two-tier classification:
1. **Keyword scoring** — Each specialty has a keyword list; the one with the highest non-ambiguous score wins.
2. **Gemini AI fallback** — If scores are too close, Gemini 2.5-Flash classifies based on the full job description.

| Specialty Code | Title |
|---|---|
| `fisi` | Fachinformatiker für Systemintegration |
| `fiae` | Fachinformatiker für Anwendungsentwicklung |
| `fidp` | Fachinformatiker für Daten- und Prozessanalyse |
| `kfdm` | Kaufmann für Digitalisierungsmanagement |

### Stage 4: Generate
**File:** `services/generator.py`

For each approved job, Gemini extracts structured data (contact name, company, reference number, location) and writes 1–2 custom sentences connecting the applicant's skills to the specific role. This is injected into a specialty-specific `.txt` template to produce the final cover letter.

A separate email template is also populated for the Gmail body.

Gemini models used: `gemini-2.5-flash` (primary) → `gemini-2.5-pro` (fallback).

### Stage 5: Fire
**Files:** `services/pdf_builder.py`, `services/gmail_service.py`, `services/sheets.py`

Three sub-steps:
1. **PDF Build** — Cover letter injected into a Google Docs template → exported as PDF → merged with the specialty CV and static Anlagen using `pypdf`.
2. **Draft Creation** — Gmail API creates a draft with the PDF attached.
3. **Send** — Drafts are sent with a daily rate limit (450/day) to stay safely under Gmail's 500-email cap.

All sent applications are logged to a Google Sheet (status, company, URL, contact, dates).

---

## Database Schema

```sql
CREATE TABLE jobs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    source      TEXT,       -- 'ausbildung.de' | 'manual' | 'manual_link'
    url         TEXT,
    company     TEXT NOT NULL,
    title       TEXT NOT NULL,
    location    TEXT,
    description TEXT,
    contact     TEXT,
    email       TEXT,
    specialty   TEXT,       -- fisi | fiae | fidp | kfdm
    status      TEXT,       -- new | approved | skipped | generated | sent
    created_at  TEXT,
    updated_at  TEXT,
    UNIQUE(company, title)
);

CREATE TABLE applications (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id          INTEGER REFERENCES jobs(id),
    specialty       TEXT,
    cover_letter    TEXT,
    email_subject   TEXT,
    email_body      TEXT,
    pdf_path        TEXT,
    gmail_draft_id  TEXT,
    status          TEXT,   -- generated | sent
    created_at      TEXT,
    sent_at         TEXT,
    UNIQUE(job_id)
);
```

---

## Module Map

```
Job_Application_Automation/
├── cannon.py          CLI: serve | harvest | classify | generate | stats
├── server.py          FastAPI: all REST endpoints
├── config/
│   └── settings.py    Paths, API keys (from .env), specialty config
├── database/
│   └── db.py          All SQLite CRUD + analytics queries
├── services/
│   ├── scraper.py     ausbildung.de scraping + email extraction
│   ├── classifier.py  Keyword + AI classification
│   ├── generator.py   Gemini cover letter + email generation
│   ├── pdf_builder.py Google Docs template → PDF merge
│   ├── gmail_service.py Gmail draft creation + sending
│   ├── sheets.py      Google Sheets logging
│   └── google_auth.py OAuth2 token management + service clients
├── frontend/
│   ├── index.html     Single-page dashboard (5 panels)
│   ├── style.css      Dark glassmorphism UI
│   └── app.js         All frontend logic (fetch, render, state)
└── templates/
    ├── fisi.txt / fiae.txt / fidp.txt / kfdm.txt  Cover letter templates
    └── email.txt      Email body template
```

---

## Security Model

- All secrets (`GEMINI_API_KEY`, `GOOGLE_SHEET_ID`, `TEMPLATE_DOC_ID`) are loaded from a `.env` file via `python-dotenv`. Never hardcoded.
- Google OAuth credentials (`credentials.json`) and cached tokens (`token.pickle`) are git-ignored.
- The database (`cannon.db`) is git-ignored — it contains scraped job data.
- Personal documents (`assets/*.pdf`) are git-ignored.
- The server binds to `0.0.0.0:8000` — intended for **local use only**. Do not expose it to the internet without adding authentication.
