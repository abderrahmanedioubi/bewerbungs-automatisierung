import streamlit as st
import os
import io
import base64
import pickle
import time
import datetime
import requests
import gspread
import pandas as pd
from bs4 import BeautifulSoup
from google import genai
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build
from pypdf import PdfWriter
from email.message import EmailMessage

# ==========================================
# 1. CONFIGURATION & STATE
# ==========================================
st.set_page_config(page_title="Dioubi Job Bot", layout="wide", page_icon="🚀")

# Constants
SHEET_ID = os.environ.get('GOOGLE_SHEET_ID')
TEMPLATE_DOC_ID = os.environ.get('TEMPLATE_DOC_ID')
GEMINI_API_KEY = os.environ.get('GEMINI_API_KEY')
STATIC_ANLAGEN_PATH = 'Anlagen.pdf'
SCOPES = [
    'https://www.googleapis.com/auth/spreadsheets',
    'https://www.googleapis.com/auth/drive',
    'https://www.googleapis.com/auth/documents',
    'https://www.googleapis.com/auth/gmail.compose'
]

# Initialize Session State
if 'generated_cover' not in st.session_state: st.session_state.generated_cover = ""
if 'generated_email' not in st.session_state: st.session_state.generated_email = ""
if 'extracted_data' not in st.session_state: st.session_state.extracted_data = {}
if 'current_row_index' not in st.session_state: st.session_state.current_row_index = None


# ==========================================
# 2. CACHED AUTHENTICATION (SPEEDS UP APP)
# ==========================================
@st.cache_resource
def get_services():
    creds = None
    if os.path.exists('token.pickle'):
        with open('token.pickle', 'rb') as token:
            creds = pickle.load(token)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            flow = InstalledAppFlow.from_client_secrets_file('credentials.json', SCOPES)
            creds = flow.run_local_server(port=0)
        with open('token.pickle', 'wb') as token:
            pickle.dump(creds, token)

    gc = gspread.authorize(creds)
    drive = build('drive', 'v3', credentials=creds)
    docs = build('docs', 'v1', credentials=creds)
    gmail = build('gmail', 'v1', credentials=creds)
    client = genai.Client(api_key=GEMINI_API_KEY)

    return gc, drive, docs, gmail, client


try:
    gc, drive_service, docs_service, gmail_service, client = get_services()
    st.sidebar.success("✅ Google Services Connected")
except Exception as e:
    st.error(f"Auth Error: {e}")
    st.stop()


# ==========================================
# 3. HELPER FUNCTIONS
# ==========================================
def get_sheet_data():
    sh = gc.open_by_key(SHEET_ID)
    ws = sh.sheet1
    data = ws.get_all_records()
    return pd.DataFrame(data), ws


def scrape_job_text(url):
    if not url: return None
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
    try:
        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code == 200:
            soup = BeautifulSoup(response.text, 'html.parser')
            for script in soup(["script", "style", "nav", "footer", "header"]):
                script.extract()
            text = soup.get_text(separator=' ')
            lines = (line.strip() for line in text.splitlines())
            clean_text = '\n'.join(chunk for line in lines for chunk in line.split("  ") if chunk)
            return clean_text[:8000]
        return None
    except Exception as e:
        st.error(f"Scraping failed: {e}")
        return None


def run_ai_generation(job_desc, job_link):
    datum_heute = datetime.date.today().strftime("%d.%m.%Y")

    prompt = f"""
    ROLE: You are a professional German Career Consultant helping Abderrahmane Dioubi apply for IT vocational training (Ausbildung).

    ABDERRAHMANE'S PROFILE:
    - Name: Abderrahmane Dioubi
    - Address: Baraki Cité 2004 Bt 44A 11, 16027, Algier (Algerien)
    - Contact: Abderrahmane.dioubi@gmail.com | +213 658011613
    - Availability: August/September 2026
    - Key Strength 1 (Logistics/ERP): Built an ERP in Google Sheets for his E-commerce business (1,000 monthly orders) and connected it via API to logistics providers.
    - Key Strength 2 (Coding): Built "The German Algorithm" using Python/HTML in Anki to learn German from A0 to B1 in <3 months.
    - Key Strength 3 (Math): Baccalaureate in Math (Excellent grade) + 1 year University.

    INPUT JOB:
    Link: {job_link}
    Text: '''{job_desc[:4000]}...'''

    TASK: Generate 3 outputs.
    1. Language: German (B2).
    2. Framing: Use "Self-Taught" framing.
    3. Adaptation: Systemintegration (Hardware/API focus) vs Anwendungsentwicklung (Code/Python focus).

    FORMAT:
    ###DATA_START###
    Company: [Exact Company Name]
    Email: [Recruiter Email or Unknown]
    Contact: [Contact Person or Unknown]
    JobTitle: [Exact Job Title]
    ###DATA_END###

    TEIL 1: DAS ANSCHREIBEN
    {datum_heute}
    [Company Name]
    [Contact Person]
    [Address]
    Bewerbung als [Exact Job Title]
    Sehr geehrte(r) [Name],
    Sie suchen keinen theoretischen Anfänger, sondern jemanden, der technische Lösungen für reale Probleme entwickeln kann. Da ich meinen eigenen E-Commerce-Handel durch selbst programmierte Automatisierungslösungen skaliert habe, bringe ich genau diese praktische Erfahrung mit. Nun möchte ich meine Fähigkeiten durch Ihre Ausbildung auf ein professionelles Niveau heben.
    Warum sollten Sie mich ausbilden?
    Weil ich die Logik der IT-Systeme bereits in der Praxis anwende:
    * **Problemlösungskompetenz:** [Adapt: ERP, API, Logistics].
    * **Technische Kreativität:** [Adapt: German Algorithm, Python/HTML].
    * **Mathematisches Fundament:** Durch mein Abitur in Mathematik (Note: sehr gut) und mein universitäres Studienjahr bringe ich das nötige logische Verständnis für komplexe IT-Abläufe mit.
    Warum Deutschland und [Company Name]?
    Ich schätze die deutsche strukturierte Arbeitsweise. Als Autodidakt habe ich mir funktionale Lösungen erarbeitet. Nun möchte ich lernen, diese nach deutschen Industriestandards professionell, sicher und skalierbar umzusetzen. [Insert 1 specific sentence about company].
    Ich bin ab August 2026 verfügbar.
    Mit freundlichen Grüßen
    Abderrahmane Dioubi

    ###EMAIL_START###
    TEIL 2: DIE E-MAIL
    Subject: Bewerbung als [Job Title] - Abderrahmane Dioubi
    Sehr geehrte(r) [Name],
    anbei erhalten Sie meine Bewerbung für die Ausbildung zum [Job Title].
    Warum ich? Ich bringe nicht nur Schulwissen mit, sondern habe bereits ein eigenes ERP-System programmiert und APIs integriert.
    Ich freue mich auf Ihr Feedback.
    Mit freundlichen Grüßen
    Abderrahmane Dioubi
    ###EMAIL_END###
    """

    models = ["gemini-3-pro-preview", "gemini-3-flash-preview", "gemini-2.5-pro"]

    for model in models:
        try:
            response = client.models.generate_content(model=model, contents=prompt)
            full_text = response.text

            # Parsing logic
            extracted = {'Contact': 'Unknown', 'JobTitle': 'Fachinformatiker', 'Company': 'Unknown', 'Email': 'Unknown'}
            if "###DATA_START###" in full_text:
                data_part = full_text.split("###DATA_START###")[1].split("###DATA_END###")[0]
                for line in data_part.splitlines():
                    if "Contact:" in line: extracted['Contact'] = line.replace("Contact:", "").strip()
                    if "JobTitle:" in line: extracted['JobTitle'] = line.replace("JobTitle:", "").strip()
                    if "Company:" in line: extracted['Company'] = line.replace("Company:", "").strip()
                    if "Email:" in line: extracted['Email'] = line.replace("Email:", "").strip()
                full_text = full_text.split("###DATA_END###")[1]

            cover, email = "", ""
            if "###EMAIL_START###" in full_text:
                parts = full_text.split("###EMAIL_START###")
                cover = parts[0].replace("TEIL 1: DAS ANSCHREIBEN", "").strip()
                email = parts[1].replace("TEIL 2: DIE E-MAIL", "").replace("###EMAIL_END###", "").strip()
                return cover, email, extracted
        except Exception:
            continue
    return None, None, None


def finalize_application(cover, email, data, row_idx, ws):
    # 1. Create PDF
    copy_meta = {'name': f'Bewerbung_{data["Company"]}'}
    copy_file = drive_service.files().copy(fileId=TEMPLATE_DOC_ID, body=copy_meta).execute()
    copy_id = copy_file['id']

    reqs = [{'replaceAllText': {'containsText': {'text': '{{Body}}', 'matchCase': True}, 'replaceText': cover}}]
    docs_service.documents().batchUpdate(documentId=copy_id, body={'requests': reqs}).execute()

    pdf_content = drive_service.files().export_media(fileId=copy_id, mimeType='application/pdf').execute()
    drive_service.files().delete(fileId=copy_id).execute()

    merger = PdfWriter()
    merger.append(io.BytesIO(pdf_content))
    if os.path.exists(STATIC_ANLAGEN_PATH):
        merger.append(STATIC_ANLAGEN_PATH)

    output = io.BytesIO()
    merger.write(output)
    pdf_bytes = output.getvalue()

    # 2. Create Draft
    msg = EmailMessage()
    msg.set_content(email)
    msg['To'] = data['Email'] if data['Email'] != 'Unknown' else ''
    msg['Subject'] = f"Bewerbung als {data['JobTitle']} - {data['Company']}"
    filename = f"Bewerbung_Dioubi_{data['Company']}.pdf"
    msg.add_attachment(pdf_bytes, maintype='application', subtype='pdf', filename=filename)

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    gmail_service.users().drafts().create(userId="me", body={'message': {'raw': raw}}).execute()

    # 3. Update Sheet
    today_str = datetime.date.today().strftime("%d/%m/%Y")
    follow_up = (datetime.date.today() + datetime.timedelta(days=14)).strftime("%d/%m/%Y")

    ws.update_cell(row_idx + 2, 1, 'Done')  # Status col 1
    # Note: A robust implementation would map column names to indices dynamically
    # Here we assume standard columns. You might want to update specific cells.

    return filename


# ==========================================
# 4. UI LAYOUT
# ==========================================

st.title("🇩🇿 ➡️ 🇩🇪 Application Automator")

# --- TAB 1: DASHBOARD ---
tab1, tab2 = st.tabs(["📋 Job List", "🤖 AI Processor"])

with tab1:
    if st.button("Refresh Sheet"):
        st.cache_data.clear()

    df, ws = get_sheet_data()

    # Filtering
    status_filter = st.selectbox("Filter Status", ["All", "Open", "Done"], index=1)
    if status_filter != "All":
        display_df = df[df['Status'] == status_filter]
    else:
        display_df = df

    st.dataframe(display_df, use_container_width=True)

# --- TAB 2: PROCESSOR ---
with tab2:
    col1, col2 = st.columns([1, 2])

    with col1:
        st.subheader("1. Select Job")
        # Get open jobs
        open_jobs = df[df['Status'] == 'Open']

        if open_jobs.empty:
            st.info("No open jobs found!")
        else:
            job_choice = st.selectbox(
                "Choose a company:",
                open_jobs['Company'].tolist() if 'Company' in open_jobs.columns else open_jobs.index,
                format_func=lambda x: f"{x} (Row {open_jobs[open_jobs['Company'] == x].index[0] + 2})"
            )

            # Get selected row data
            selected_row = open_jobs[open_jobs['Company'] == job_choice].iloc[0]
            st.session_state.current_row_index = open_jobs[open_jobs['Company'] == job_choice].index[0]

            st.text_input("Job Link", value=selected_row.get('Job_Link', ''), disabled=True)
            manual_desc = st.text_area("Job Description (Preview)",
                                       value=selected_row.get('Job_Description', '')[:500] + "...", height=150)

            if st.button("🚀 Scrape & Generate AI", type="primary"):
                with st.status("Processing...", expanded=True) as status:
                    link = selected_row.get('Job_Link', '')
                    desc = selected_row.get('Job_Description', '')

                    if link and len(desc) < 50:
                        st.write("🕷️ Scraping website...")
                        scraped = scrape_job_text(link)
                        if scraped: desc = scraped

                    st.write("🧠 Thinking (Gemini 3)...")
                    cover, email, data = run_ai_generation(desc, link)

                    if cover:
                        st.session_state.generated_cover = cover
                        st.session_state.generated_email = email
                        st.session_state.extracted_data = data
                        status.update(label="AI Generation Complete!", state="complete", expanded=False)
                    else:
                        status.update(label="AI Failed", state="error")

    with col2:
        st.subheader("2. Review & Finalize")

        if st.session_state.generated_cover:
            # Metadata Editor
            with st.expander("Extracted Data (Editable)", expanded=True):
                c1, c2, c3 = st.columns(3)
                st.session_state.extracted_data['Company'] = c1.text_input("Company",
                                                                           st.session_state.extracted_data.get(
                                                                               'Company', ''))
                st.session_state.extracted_data['Contact'] = c2.text_input("Contact Person",
                                                                           st.session_state.extracted_data.get(
                                                                               'Contact', ''))
                st.session_state.extracted_data['Email'] = c3.text_input("Recruiter Email",
                                                                         st.session_state.extracted_data.get('Email',
                                                                                                             ''))

            # Content Editor
            tab_cover, tab_email = st.tabs(["📄 Cover Letter", "📧 Email Body"])

            with tab_cover:
                st.session_state.generated_cover = st.text_area("Edit Cover Letter", st.session_state.generated_cover,
                                                                height=600)

            with tab_email:
                st.session_state.generated_email = st.text_area("Edit Email Draft", st.session_state.generated_email,
                                                                height=300)

            st.divider()

            # Final Action
            if st.button("✅ Create PDF, Draft Gmail & Update Sheet"):
                with st.spinner("Finalizing..."):
                    filename = finalize_application(
                        st.session_state.generated_cover,
                        st.session_state.generated_email,
                        st.session_state.extracted_data,
                        st.session_state.current_row_index,
                        ws
                    )
                    st.success(f"Success! Created {filename} and saved draft.")
                    st.balloons()
                    time.sleep(2)
                    st.rerun()
        else:
            st.info("👈 Select a job and click 'Scrape & Generate' to start.")