# 💼 Bewerber-Assistent

An end-to-end AI workflow assistant that orchestrates the job application lifecycle. It scrapes structured data, classifies entries, and generates personalized PDF documents while keeping the user in full control — built with Python, FastAPI, and Google Cloud APIs.

## What It Does

```
Web Scraping → AI Classification → Template Matching → PDF Generation → Email Delivery
```

1. **Harvests** structured data from web sources using BeautifulSoup
2. **Classifies** entries by category using the Gemini API (Google AI)
3. **Generates** tailored documents from templates using the Google Docs API
4. **Delivers** finished PDFs via Gmail API with tracking

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────┐
│  Web Scraper │────▶│  Gemini API  │────▶│ Google Docs API │
│ BeautifulSoup│     │ Classification│     │ PDF Generation  │
└─────────────┘     └──────────────┘     └────────┬────────┘
                                                   │
                    ┌──────────────┐     ┌─────────▼────────┐
                    │   SQLite DB  │     │    Gmail API     │
                    │   Tracking   │◀────│    Delivery      │
                    └──────────────┘     └──────────────────┘
```

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| API Framework | FastAPI |
| AI/LLM | Google Gemini API |
| Cloud Services | Gmail API, Google Drive API, Google Docs API, Google Sheets API |
| Web Scraping | BeautifulSoup, Requests |
| Database | SQLite |
| Auth | OAuth 2.0 (Google Cloud) |
| Config | python-dotenv |

## Key Features

- **AI-Powered Classification** — Uses Gemini to categorize scraped entries into predefined types with high accuracy
- **Template Engine** — Dynamically populates Google Docs templates with structured data and exports as PDF
- **Batch Processing** — CLI tool (`cannon.py`) for processing large volumes with rate limiting
- **Pipeline Statistics** — Built-in tracking and reporting for conversion rates across the pipeline
- **Secure by Design** — All credentials via environment variables, OAuth 2.0 for Google APIs, no hardcoded secrets

## CLI Usage

```bash
python cannon.py harvest    # Scrape new entries from configured sources
python cannon.py classify   # Run AI classification on unprocessed entries
python cannon.py generate   # Generate documents from templates
python cannon.py stats      # View pipeline statistics
```

## Setup

```bash
git clone https://github.com/abderrahmanedioubi/ai-document-pipeline.git
cd ai-document-pipeline
pip install -r requirements.txt
cp .env.example .env        # Add your API keys
```

## What I Learned

This project taught me how to integrate multiple cloud APIs into a cohesive pipeline, handle rate limits and error recovery in batch processing, and use LLMs for practical classification tasks beyond chat interfaces.

## License

MIT
