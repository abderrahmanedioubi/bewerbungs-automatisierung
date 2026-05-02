"""Google OAuth and service initialization."""
import os
import pickle
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
import gspread
from google import genai
from config.settings import SCOPES, GEMINI_API_KEY, BASE_DIR

_services = None


def get_services():
    """Get or create cached Google service clients."""
    global _services
    if _services:
        return _services

    creds = None
    token_path = BASE_DIR / "token.pickle"
    creds_path = BASE_DIR / "credentials.json"

    if token_path.exists():
        with open(token_path, "rb") as f:
            creds = pickle.load(f)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            try:
                creds.refresh(Request())
            except Exception as e:
                print(f"Token refresh failed ({e}), re-authenticating...")
                flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
                creds = flow.run_local_server(port=0)
        else:
            flow = InstalledAppFlow.from_client_secrets_file(str(creds_path), SCOPES)
            creds = flow.run_local_server(port=0)
        with open(token_path, "wb") as f:
            pickle.dump(creds, f)

    _services = {
        "gspread": gspread.authorize(creds),
        "drive": build("drive", "v3", credentials=creds),
        "docs": build("docs", "v1", credentials=creds),
        "gmail": build("gmail", "v1", credentials=creds),
        "gemini": genai.Client(api_key=GEMINI_API_KEY),
    }
    return _services


def get_gemini():
    """Get the Gemini client."""
    return get_services()["gemini"]


def get_gmail():
    """Get the Gmail service."""
    return get_services()["gmail"]


def get_drive():
    """Get the Drive service."""
    return get_services()["drive"]


def get_docs():
    """Get the Docs service."""
    return get_services()["docs"]


def get_gspread():
    """Get the gspread client."""
    return get_services()["gspread"]
