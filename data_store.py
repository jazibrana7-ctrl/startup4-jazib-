"""
data_store.py
--------------
All reads/writes to the shared Google Sheet live here, so both app.py
(the Streamlit app) and daily_email_alert.py (the standalone scheduled
script) talk to the data the exact same way.

Why Google Sheets and not st.session_state:
st.session_state is private to a single browser session. Two partners
logging in from two different browsers would each see an EMPTY ledger,
not the shared one. Google Sheets is free, persists forever, and every
partner's app instance reads/writes the same underlying file.
"""

from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials

LEDGER_HEADERS = ["Date", "Type", "Category", "Amount", "Description", "AddedBy", "LoggedAt"]
AUDIT_HEADERS = ["Timestamp", "User", "Action", "Details"]
DRIVER_HEADERS = ["Name", "CNIC", "License", "Residence", "AddedBy", "LoggedAt"]
SETTINGS_HEADERS = ["Key", "Value"]

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]


def get_client(service_account_info: dict) -> gspread.Client:
    """Build an authorized gspread client from a service-account dict."""
    creds = Credentials.from_service_account_info(service_account_info, scopes=SCOPES)
    return gspread.authorize(creds)


def _ensure_worksheet(sh, title: str, headers: list[str]):
    """Get a worksheet by name, creating it with headers if it doesn't exist yet."""
    try:
        ws = sh.worksheet(title)
    except gspread.exceptions.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=1000, cols=max(10, len(headers)))
        ws.append_row(headers)
        return ws

    # Make sure a brand-new-but-empty sheet still has its header row.
    if not ws.row_values(1):
        ws.append_row(headers)
    return ws


class RickshawStore:
    """One instance wraps the whole spreadsheet (Ledger, AuditLog, Drivers, Settings)."""

    def __init__(self, client: gspread.Client, sheet_id: str):
        self.sh = client.open_by_key(sheet_id)
        self.ledger_ws = _ensure_worksheet(self.sh, "Ledger", LEDGER_HEADERS)
        self.audit_ws = _ensure_worksheet(self.sh, "AuditLog", AUDIT_HEADERS)
        self.drivers_ws = _ensure_worksheet(self.sh, "Drivers", DRIVER_HEADERS)
        self.settings_ws = _ensure_worksheet(self.sh, "Settings", SETTINGS_HEADERS)

    # ---------------------------------------------------------------- Ledger
    def read_ledger(self) -> list[dict]:
        return self.ledger_ws.get_all_records()

    def append_ledger_row(self, date_str, trans_type, category, amount, description, added_by):
        row = [
            date_str,
            trans_type,
            category,
            amount,
            description,
            added_by,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ]
        self.ledger_ws.append_row(row, value_input_option="USER_ENTERED")
        self.log_audit(added_by, "Add Transaction", f"{trans_type}/{category} PKR {amount} — {description}")

    # NOTE: intentionally no delete/clear method for the ledger — by design,
    # entries can only be added, never removed, so the log stays a true record.

    # ------------------------------------------------------------------ Audit
    def log_audit(self, user: str, action: str, details: str):
        self.audit_ws.append_row(
            [datetime.now().strftime("%Y-%m-%d %H:%M:%S"), user, action, details],
            value_input_option="USER_ENTERED",
        )

    def read_audit_log(self) -> list[dict]:
        return self.audit_ws.get_all_records()

    # ---------------------------------------------------------------- Drivers
    def read_drivers(self) -> list[dict]:
        return self.drivers_ws.get_all_records()

    def append_driver(self, name, cnic, license_no, residence, added_by):
        self.drivers_ws.append_row(
            [name, cnic, license_no, residence, added_by, datetime.now().strftime("%Y-%m-%d %H:%M:%S")],
            value_input_option="USER_ENTERED",
        )
        self.log_audit(added_by, "Add Driver", f"{name} ({cnic})")

    def remove_driver(self, cnic: str, removed_by: str):
        cell = self.drivers_ws.find(cnic)
        if cell is None:
            return False
        # Confirm the match is actually in the CNIC column, not another field.
        row_values = self.drivers_ws.row_values(cell.row)
        if len(row_values) < 2 or row_values[1] != cnic:
            return False
        name = row_values[0]
        self.drivers_ws.delete_rows(cell.row)
        self.log_audit(removed_by, "Remove Driver", f"{name} ({cnic})")
        return True

    # --------------------------------------------------------------- Settings
    def get_setting(self, key: str, default=None):
        records = self.settings_ws.get_all_records()
        for r in records:
            if r.get("Key") == key:
                return r.get("Value")
        return default

    def set_setting(self, key: str, value, changed_by: str):
        cell = self.settings_ws.find(key)
        old_value = None
        if cell is None:
            self.settings_ws.append_row([key, value], value_input_option="USER_ENTERED")
        else:
            old_value = self.settings_ws.cell(cell.row, 2).value
            self.settings_ws.update_cell(cell.row, 2, value)
        if str(old_value) != str(value):
            self.log_audit(changed_by, "Update Setting", f"{key}: {old_value} → {value}")
