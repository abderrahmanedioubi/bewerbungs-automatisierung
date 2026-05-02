import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Paths ──────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = BASE_DIR / "assets"
TEMPLATES_DIR = BASE_DIR / "templates"
OUTPUT_DIR = BASE_DIR / "output"
COVER_LETTERS_DIR = OUTPUT_DIR / "cover_letters"
DB_PATH = BASE_DIR / "cannon.db"

OUTPUT_DIR.mkdir(exist_ok=True)
COVER_LETTERS_DIR.mkdir(exist_ok=True)

# ── API Keys ───────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GOOGLE_SHEET_ID = os.getenv("GOOGLE_SHEET_ID", "")
TEMPLATE_DOC_ID = os.getenv("TEMPLATE_DOC_ID", "")

# ── Google OAuth ───────────────────────────────────────
SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/documents",
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
]

# ── Specialty Tracks ───────────────────────────────────
SPECIALTY_MAP = {
    "fisi": {
        "code": "fisi",
        "title": "Fachinformatiker für Systemintegration",
        "short": "FiSi",
        "cv_file": "CV_SI.pdf",
        "template_file": "fisi.txt",
        "keywords": [
            "systemintegration", "netzwerk", "server", "infrastruktur",
            "it-systeme", "hardware", "support", "helpdesk", "admin",
            "cloud", "virtualisierung", "firewall", "linux", "windows server",
        ],
    },
    "fiae": {
        "code": "fiae",
        "title": "Fachinformatiker für Anwendungsentwicklung",
        "short": "FiAe",
        "cv_file": "CV_AE.pdf",
        "template_file": "fiae.txt",
        "keywords": [
            "anwendungsentwicklung", "software", "programmier", "entwickl",
            "java", "python", "c#", "web", "frontend", "backend", "app",
            "datenbank", "sql", "agil", "scrum", "devops", "api",
        ],
    },
    "fidp": {
        "code": "fidp",
        "title": "Fachinformatiker für Daten- und Prozessanalyse",
        "short": "FiDP",
        "cv_file": "CV_DPA.pdf",
        "template_file": "fidp.txt",
        "keywords": [
            "daten", "prozess", "analyse", "business intelligence",
            "reporting", "dashboard", "erp", "sap", "automatisierung",
            "workflow", "optimierung", "kpi", "digitalisierung",
        ],
    },
    "kfdm": {
        "code": "kfdm",
        "title": "Kaufmann für Digitalisierungsmanagement",
        "short": "KfDM",
        "cv_file": "CV_DM.pdf",
        "template_file": "kfdm.txt",
        "keywords": [
            "digitalisierung", "kaufmann", "kauffrau", "management",
            "it-beschaffung", "it-projekt", "digital", "einkauf",
            "prozessmanagement", "transformation", "wirtschaft",
        ],
    },
}

# ── Personal Info (for templates) ──────────────────────
APPLICANT = {
    "name": "Abderrahmane Dioubi",
    "dob": "28.07.2002",
    "address": "Kaddour Boualem 2004 Bt 44 11A",
    "postal": "16027 Algier (Algerien)",
    "phone": "+213658011613",
    "email": "Abderrahmane.dioubi@gmail.com",
    "availability": "August/September 2026",
}

# ── Gemini Models (fallback chain) ─────────────────────
GEMINI_MODELS = [
    "gemini-2.5-flash",
    "gemini-2.5-pro",
]

# ── Gmail ──────────────────────────────────────────────
DAILY_SEND_LIMIT = 450  # Stay safely under 500
