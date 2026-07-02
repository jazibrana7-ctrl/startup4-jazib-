# 🛺 Rickshaw Hisab

A multi-partner Streamlit ledger app for a loader-rickshaw business:
individual partner logins, a shared permanent ledger, a full audit trail
of who-changed-what-when, driver profiles, a fuel efficiency tracker, and
a daily email summary sent to every partner.

## How the pieces fit together

- **app.py** — the Streamlit app itself.
- **data_store.py** — shared code that reads/writes the Google Sheet (used by both app.py and the email script).
- **daily_email_alert.py** — a standalone script that emails every partner a summary. It does **not** run inside Streamlit — see "Daily email" below for why.
- **Google Sheet** — the actual database. Every partner's login points at the same sheet, so everyone sees the same ledger.

Data no longer lives in `st.session_state` because session state is private
to one browser session — two partners logging in separately would each see
an empty ledger otherwise.

## 1. Create the Google Sheet backend

1. Create a new Google Sheet (any name). Copy the ID from its URL:
   `https://docs.google.com/spreadsheets/d/`**`THIS_PART`**`/edit`
2. Go to the [Google Cloud Console](https://console.cloud.google.com/), create a project, and enable the **Google Sheets API** and **Google Drive API**.
3. Go to *APIs & Services → Credentials → Create Credentials → Service Account*. Give it any name.
4. Open the new service account → *Keys → Add Key → Create new key → JSON*. This downloads a JSON file — keep it private.
5. Open your Google Sheet, click **Share**, and share it with the `client_email` address from that JSON file, as **Editor**.
6. The app will automatically create the `Ledger`, `AuditLog`, `Drivers`, and `Settings` tabs the first time it runs — you don't need to set those up manually.

## 2. Set up partner logins and secrets

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and fill it in:

- `[google_sheet] sheet_id` — the ID from step 1.
- `[gcp_service_account]` — every field from the JSON file you downloaded in step 1.
- `[cookie] key` — any long random string (this signs the "stay logged in" cookie).
- `[credentials.usernames.*]` — one block per partner, with a real name, email, and a password of their choosing. Passwords are hashed automatically before use — you don't need to hash them yourself.

**`.streamlit/secrets.toml` is in `.gitignore` and must never be pushed to GitHub.**

On Streamlit Community Cloud, don't upload the file — instead paste the same TOML content into your app's *Settings → Secrets* box.

## 3. Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

## 4. Deploy on Streamlit Cloud

1. Push this repo to GitHub (secrets.toml stays out, thanks to `.gitignore`).
2. Go to [share.streamlit.io](https://share.streamlit.io), connect the repo, point it at `app.py`.
3. Paste your secrets.toml content into *App settings → Secrets*.

## 5. Daily email alerts

Streamlit apps only execute while a browser tab is open on them — there's no
built-in daily clock. So the daily email is a **separate** scheduled job
using GitHub Actions (free), which runs `daily_email_alert.py` once a day
regardless of whether the app is open.

Setup:

1. Go to your GitHub repo → *Settings → Secrets and variables → Actions* and add these repository secrets:
   - `GCP_SERVICE_ACCOUNT_JSON` — paste the **entire contents** of the service account JSON file from step 1.
   - `SHEET_ID` — same sheet ID as in secrets.toml.
   - `GMAIL_ADDRESS` — the Gmail address to send from.
   - `GMAIL_APP_PASSWORD` — a 16-character [Gmail App Password](https://myaccount.google.com/apppasswords) (requires 2-Step Verification turned on for that Gmail account — it's not your normal Gmail password).
   - `PARTNER_EMAILS_JSON` — a JSON list, e.g.
     ```json
     [{"name": "Jazib Ali", "email": "jazib@example.com"},
      {"name": "Abdullah Ch", "email": "abdullah@example.com"},
      {"name": "Agha Changaiz", "email": "agha@example.com"}]
     ```
2. The workflow in `.github/workflows/daily_email.yml` is scheduled for 15:00 UTC (8 PM Pakistan time). Edit the `cron` line there if you want a different time.
3. To test it immediately without waiting for the schedule: go to the repo's *Actions* tab → *Daily Rickshaw Hisab Email* → *Run workflow*.

## Notes on what changed from the single-user version

- **Login required** — no one can open the ledger without a partner account. Partners cannot log into each other's accounts.
- **Audit Log tab** — every add (transaction, driver) and every settings change is timestamped and attributed to whoever did it. Nothing is silently overwritten.
- **The ledger can no longer be cleared** — entries can only be added, by design, so it stays a permanent record. (CSV export/backup is still available.)
- **Driver photos are session-only** — Google Sheets isn't a good place to store images, so photos display for your current visit but aren't part of the permanent record. If you want photos saved permanently, the next step would be Google Drive storage linked by CNIC — happy to add that if useful.
- **Adding/removing partners** now means editing `secrets.toml` (or Streamlit Cloud's Secrets box), not a sidebar button — this is intentional, since partner accounts are a security-sensitive change.
