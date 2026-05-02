<div align="center">

# 💣 Bewerbungs-Automatisierung

**A full-stack pipeline that automates German Ausbildung job applications —**
**from scraping job boards to sending personalized emails, in one dashboard.**

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![Gemini](https://img.shields.io/badge/Gemini_2.5-AI_Powered-4285F4?style=flat&logo=google&logoColor=white)](https://ai.google.dev)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

![Dashboard Overview](docs/screenshots/harvest.png)

</div>

---

## What It Does

Applying to dozens of German IT Ausbildung positions by hand means filling out the same forms, writing nearly identical cover letters, and tracking everything in a spreadsheet — for every single company. This tool automates that entire workflow:

1. **Harvest** — Scrapes `ausbildung.de` for relevant listings across 4 IT specialty tracks
2. **Triage** — Review and approve/skip jobs in a dashboard UI
3. **Classify** — Automatically assigns each job to the correct specialty (FiSi, FiAe, FiDP, KfDM) using keyword scoring + Gemini AI fallback
4. **Generate** — Gemini writes a tailored cover letter and email for each job, using specialty-specific templates and company-specific custom sentences
5. **Build PDFs** — Assembles the final application PDF (Anschreiben + specialty CV + Anlagen) via Google Docs
6. **Fire** — Creates Gmail drafts and sends them in batch with rate limiting (450/day max)
7. **Log** — All sent applications are tracked in a Google Sheet with follow-up dates

---

## Screenshots

| Harvest & Quick-Add | Triage Queue |
|:---:|:---:|
| ![Harvest](docs/screenshots/harvest.png) | ![Triage](docs/screenshots/triage.png) |

| 4-Step Cannon Pipeline | Application Review |
|:---:|:---:|
| ![Cannon](docs/screenshots/cannon.png) | ![Review](docs/screenshots/review.png) |

<div align="center">

**Analytics Dashboard**

![Analytics](docs/screenshots/analytics.png)

</div>

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Uvicorn |
| Frontend | Vanilla HTML/CSS/JS (dark glassmorphism UI) |
| Database | SQLite with WAL mode and indexed queries |
| AI | Google Gemini 2.5-Flash (Pro fallback chain) |
| Google APIs | Gmail, Drive, Docs, Sheets |
| Scraping | `httpx` (async), `BeautifulSoup4` |
| PDF Assembly | `pypdf` merge + Google Docs template rendering |
| Auth | OAuth 2.0 with offline token caching |

---

## Project Structure

```
bewerbungs-automatisierung/
├── cannon.py          # CLI: serve | harvest | classify | generate | stats
├── server.py          # FastAPI backend — all REST endpoints
├── config/
│   └── settings.py    # Paths, API keys (from .env), specialty map
├── database/
│   └── db.py          # SQLite CRUD + analytics queries
├── services/
│   ├── scraper.py     # ausbildung.de scraping + email extraction
│   ├── classifier.py  # Keyword + Gemini AI classification
│   ├── generator.py   # Cover letter + email generation
│   ├── pdf_builder.py # Google Docs → PDF merge pipeline
│   ├── gmail_service.py  # Draft creation + sending with rate limits
│   ├── sheets.py      # Google Sheets application logging
│   └── google_auth.py # OAuth2 token management
├── frontend/
│   ├── index.html     # Single-page dashboard (5 panels)
│   ├── style.css      # Dark glassmorphism theme
│   └── app.js         # All frontend logic
└── templates/
    ├── fisi.txt / fiae.txt / fidp.txt / kfdm.txt
    └── email.txt
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- A Google Cloud project with these APIs enabled:
  - Gmail API
  - Google Drive API
  - Google Docs API
  - Google Sheets API
  - Generative Language API (Gemini)
- An OAuth 2.0 Desktop App credential (`credentials.json`)
- A Gemini API key

### Setup

**1. Clone the repository**
```bash
git clone https://github.com/YOUR_USERNAME/bewerbungs-automatisierung.git
cd bewerbungs-automatisierung
```

**2. Install dependencies**
```bash
pip install -r requirements.txt
```

**3. Configure secrets**
```bash
cp .env.example .env
# Edit .env and fill in your API keys
```

**4. Add your Google OAuth credentials**

Download `credentials.json` from Google Cloud Console and place it in the project root. It is git-ignored and will never be committed.

**5. Prepare your assets**

Place your specialty CV PDFs and Anlagen in the `assets/` directory:
```
assets/
├── CV_AE.pdf    # Anwendungsentwicklung
├── CV_DPA.pdf   # Daten- und Prozessanalyse
├── CV_SI.pdf    # Systemintegration
├── CV_DM.pdf    # Digitalisierungsmanagement
└── Anlagen.pdf  # Supporting documents
```

**6. Configure your cover letter templates**

Edit the `.txt` files in `templates/` with your personal information. Each template uses `{greeting}`, `{company}`, and `{custom_sentences}` placeholders.

**7. Run**
```bash
python cannon.py
# Opens dashboard at http://localhost:8000
```

Or use the CLI directly:
```bash
python cannon.py harvest    # Scrape job boards
python cannon.py classify   # Auto-classify all jobs
python cannon.py generate   # Generate cover letters
python cannon.py stats      # Show pipeline stats
```

---

## Pipeline in Detail

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for full diagrams, the database schema, and a module-by-module breakdown.

---

## Security

- All secrets (`GEMINI_API_KEY`, `GOOGLE_SHEET_ID`, `TEMPLATE_DOC_ID`) are loaded exclusively from `.env` via `python-dotenv`
- `credentials.json` and `token.pickle` are git-ignored — never committed
- `cannon.db` (SQLite) is git-ignored — contains scraped job data
- The server runs on localhost only and is **not intended for public exposure**

---

## License

[MIT](LICENSE) © 2026 Abderrahmane Dioubi
