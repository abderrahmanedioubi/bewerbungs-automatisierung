"""Google Sheets logging – track all sent applications."""
from datetime import datetime, timedelta
from services.google_auth import get_gspread
from config.settings import GOOGLE_SHEET_ID


def log_to_sheet(application):
    """
    Add a row to the tracking Google Sheet after sending an application.
    """
    gc = get_gspread()
    sh = gc.open_by_key(GOOGLE_SHEET_ID)
    ws = sh.sheet1

    today = datetime.now().strftime("%d/%m/%Y")
    follow_up = (datetime.now() + timedelta(days=14)).strftime("%d/%m/%Y")

    row = [
        "Sent",                                          # 1. Status
        application.get("company", ""),                  # 2. Company
        application.get("description", "")[:1500],       # 3. Job_Description
        application.get("url", ""),                      # 4. Job_Link
        application.get("job_email", ""),                # 5. Recruiter_Email
        f"{application.get('title', '')} / {application.get('specialty', '')}", # 6. Job Title / Field
        today,                                           # 7. Application Date
        "",                                              # 8. Status local
        application.get("contact", ""),                  # 9. Contact Person
        follow_up,                                       # 10. Follow-up Date
        "",                                              # 11. Interview Scheduled
        "",                                              # 12. Notes
    ]

    ws.append_row(row, value_input_option="USER_ENTERED")


async def log_batch_to_sheet(applications):
    """Log multiple applications to the sheet."""
    gc = get_gspread()
    sh = gc.open_by_key(GOOGLE_SHEET_ID)
    ws = sh.sheet1

    today = datetime.now().strftime("%d/%m/%Y")
    follow_up = (datetime.now() + timedelta(days=14)).strftime("%d/%m/%Y")

    rows = []
    for app in applications:
        rows.append([
            "Sent",                                      # 1. Status
            app.get("company", ""),                      # 2. Company
            app.get("description", "")[:1500],           # 3. Job_Description
            app.get("url", ""),                          # 4. Job_Link
            app.get("job_email", ""),                    # 5. Recruiter_Email
            f"{app.get('title', '')} / {app.get('specialty', '')}", # 6. Job Title / Field
            today,                                       # 7. Application Date
            "",                                          # 8. Status local
            app.get("contact", ""),                      # 9. Contact Person
            follow_up,                                   # 10. Follow-up Date
            "",                                          # 11. Interview Scheduled
            "",                                          # 12. Notes
        ])

    if rows:
        ws.append_rows(rows, value_input_option="USER_ENTERED")

    return len(rows)
