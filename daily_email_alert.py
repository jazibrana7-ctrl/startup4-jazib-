"""
daily_email_alert.py
---------------------
Sends every partner an email with that day's ledger entries.

This is a STANDALONE script, deliberately kept separate from app.py.
Streamlit apps only run code while a browser tab has them open — there is
no way for app.py itself to "wake up" once a day and send an email. So
instead, this script is triggered once a day by a GitHub Actions workflow
(see .github/workflows/daily_email.yml), completely independent of whether
anyone has the Streamlit app open.

Required environment variables (set as GitHub Actions secrets):
  GCP_SERVICE_ACCOUNT_JSON   - full JSON content of the service account key
  SHEET_ID                   - the Google Sheet ID (same one the app uses)
  GMAIL_ADDRESS               - the Gmail address to send from
  GMAIL_APP_PASSWORD          - a 16-character Gmail App Password (not your normal password)
  PARTNER_EMAILS_JSON         - JSON list like:
                                 [{"name": "Jazib Ali", "email": "jazib@example.com"},
                                  {"name": "Abdullah Ch", "email": "abdullah@example.com"}]
"""

import os
import json
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

from data_store import RickshawStore, get_client


def build_email_body(today_str: str, todays_rows: list[dict], running_total_income: float, running_total_expense: float) -> str:
    if not todays_rows:
        rows_html = "<p>No transactions were logged today.</p>"
    else:
        rows_html = "<table border='1' cellpadding='6' cellspacing='0' style='border-collapse:collapse;'>"
        rows_html += "<tr><th>Type</th><th>Category</th><th>Amount (PKR)</th><th>Description</th><th>Added By</th></tr>"
        for row in todays_rows:
            rows_html += (
                f"<tr><td>{row.get('Type','')}</td><td>{row.get('Category','')}</td>"
                f"<td>{row.get('Amount','')}</td><td>{row.get('Description','')}</td>"
                f"<td>{row.get('AddedBy','')}</td></tr>"
            )
        rows_html += "</table>"

    net_today = running_total_income - running_total_expense

    return f"""
    <html>
      <body style="font-family: sans-serif;">
        <h2>🛺 Rickshaw Hisab — Daily Summary for {today_str}</h2>
        {rows_html}
        <p><b>Today's income:</b> PKR {running_total_income:,.2f}<br>
           <b>Today's expenses:</b> PKR {running_total_expense:,.2f}<br>
           <b>Today's net:</b> PKR {net_today:,.2f}</p>
        <p style="color:#666; font-size:12px;">
          This is an automated daily digest. Log in to the app to see the full
          ledger, audit trail, and profit split.
        </p>
      </body>
    </html>
    """


def send_email(smtp_user: str, smtp_password: str, to_email: str, to_name: str, subject: str, html_body: str):
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = smtp_user
    msg["To"] = to_email
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(smtp_user, smtp_password)
        server.sendmail(smtp_user, to_email, msg.as_string())


def main():
    service_account_info = json.loads(os.environ["GCP_SERVICE_ACCOUNT_JSON"])
    sheet_id = os.environ["SHEET_ID"]
    gmail_address = os.environ["GMAIL_ADDRESS"]
    gmail_app_password = os.environ["GMAIL_APP_PASSWORD"]
    partners = json.loads(os.environ["PARTNER_EMAILS_JSON"])

    client = get_client(service_account_info)
    store = RickshawStore(client, sheet_id)

    today_str = datetime.now().strftime("%Y-%m-%d")
    all_rows = store.read_ledger()
    todays_rows = [r for r in all_rows if str(r.get("Date")) == today_str]

    income_today = sum(float(r["Amount"]) for r in todays_rows if r.get("Type") == "Income")
    expense_today = sum(float(r["Amount"]) for r in todays_rows if r.get("Type") == "Expense")

    body = build_email_body(today_str, todays_rows, income_today, expense_today)
    subject = f"Rickshaw Hisab — Daily Summary for {today_str}"

    for partner in partners:
        send_email(gmail_address, gmail_app_password, partner["email"], partner.get("name", ""), subject, body)
        print(f"Sent daily summary to {partner['email']}")


if __name__ == "__main__":
    main()
