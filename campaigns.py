"""Campaign software, phase 1: calling lists uploaded from Excel, kept in a real database (SQLite), exported back to Excel.

No calls are placed from here yet: that needs a telephony service. Customer data stays in one file on this computer (never uploaded to GitHub).
The database lets only ONE writer at a time; others wait their turn (SQLite does this itself, and a lock here keeps one program's writes in line).
"""
import io
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime

import openpyxl
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter

DB_PATH = os.environ.get("CAMPAIGN_DB") or os.path.join(
    os.path.dirname(os.path.abspath(os.environ.get("COMPANY_XLSX") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "company_data.xlsx"))), "ria_campaigns.db")
KINDS = ("sales", "collection", "marketing", "festival", "other")
STATUSES = ("pending", "calling", "done", "failed", "do_not_call")
MAX_ROWS = 50_000
_write_lock = threading.Lock()

# column in the database -> headings people use in their Excel files (compared without spaces, dots or case)
FIELDS = {
    "name": ("name", "customername", "naam", "customer", "borrowername"),
    "phone": ("mobile", "mobilenumber", "mobileno", "phone", "phonenumber", "phoneno", "contact", "contactnumber"),
    "loan_no": ("loannumber", "loanno", "loanaccount", "loanaccountnumber", "lan", "accountnumber"),
    "product": ("product", "loantype", "producttype"),
    "emi_amount": ("emi", "emiamount", "installment", "installmentamount", "dueamount"),
    "due_date": ("duedate", "emidate", "emiduedate"),
    "language": ("language", "bhasha"),
}
REQUIRED = {"sales": ("name", "phone"), "marketing": ("name", "phone"), "festival": ("name", "phone"), "other": ("name", "phone"),
            "collection": ("name", "phone", "loan_no", "emi_amount", "due_date")}

SCHEMA = """
CREATE TABLE IF NOT EXISTS campaigns (id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY, campaign_id INTEGER NOT NULL REFERENCES campaigns(id) ON DELETE CASCADE,
  name TEXT, phone TEXT NOT NULL, loan_no TEXT, product TEXT, emi_amount INTEGER, due_date TEXT, language TEXT,
  status TEXT NOT NULL DEFAULT 'pending', outcome TEXT, notes TEXT, updated_at TEXT NOT NULL,
  UNIQUE (campaign_id, phone, loan_no));
CREATE TABLE IF NOT EXISTS do_not_call (phone TEXT PRIMARY KEY, added_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS contacts_by_campaign ON contacts (campaign_id, status);
"""


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@contextmanager
def _db(write: bool = False):
    if write:
        _write_lock.acquire()
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        con = sqlite3.connect(DB_PATH, timeout=60)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA foreign_keys=ON")
        con.executescript(SCHEMA)
        try:
            with con:                                    # all of it, or none of it
                yield con
        finally:
            con.close()
    finally:
        if write:
            _write_lock.release()


def phone_of(value) -> str:
    """A 10-digit Indian mobile number, or "" if it is not one. Accepts +91, 0, spaces and Excel's 9.8E+09 numbers."""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    digits = re.sub(r"\D", "", str(value or ""))
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else ""


def _amount(value):
    if isinstance(value, (int, float)):
        return int(value) if value > 0 else None
    text = re.sub(r"[,\s]|rs\.?|₹", "", str(value or ""), flags=re.I)
    return int(float(text)) if re.fullmatch(r"\d+(\.\d+)?", text) and float(text) > 0 else None


def _date(value) -> str:
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    text = str(value or "").strip()
    for pattern in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%d-%b-%Y", "%d %b %Y"):          # day comes first, as written in India
        try:
            return datetime.strptime(text, pattern).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return ""


def read_excel(data: bytes, kind: str) -> tuple:
    """(good rows, problems). Each problem is "Row 5: ..." so it can be fixed in the file. Raises ValueError if the file itself is unusable."""
    if kind not in KINDS:
        raise ValueError("Choose the type of calling.")
    try:
        book = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:
        raise ValueError("This is not a readable Excel file (.xlsx).")
    rows = book.worksheets[0].iter_rows(values_only=True)
    head = next(rows, None)
    if not head:
        book.close()
        raise ValueError("The first sheet is empty.")
    keys = [re.sub(r"[^a-z]", "", str(h or "").lower()) for h in head]
    columns = {field: next((i for i, k in enumerate(keys) if k in names), None) for field, names in FIELDS.items()}
    missing = [f for f in REQUIRED[kind] if columns[f] is None]
    if missing:
        book.close()
        raise ValueError("These columns are missing in the first row: " + ", ".join(m.replace("_", " ") for m in missing))
    good, problems, seen = [], [], set()
    for number, row in enumerate(rows, 2):
        if not any(v not in (None, "") for v in row):
            continue
        if len(good) + len(problems) >= MAX_ROWS:
            problems.append(f"Row {number}: the file has more than {MAX_ROWS} rows; the rest was not read.")
            break
        get = lambda f: row[columns[f]] if columns[f] is not None and columns[f] < len(row) else None
        rec = {"name": " ".join(str(get("name") or "").split())[:80], "phone": phone_of(get("phone")), "loan_no": str(get("loan_no") or "").strip()[:40],
               "product": str(get("product") or "").strip()[:60], "emi_amount": _amount(get("emi_amount")), "due_date": _date(get("due_date")),
               "language": str(get("language") or "").strip()[:20]}
        wrong = []
        if not rec["name"]:
            wrong.append("name is empty")
        if not rec["phone"]:
            wrong.append("mobile number is not a 10-digit number")
        for field, label in (("loan_no", "loan number is empty"), ("emi_amount", "EMI amount is not a number"), ("due_date", "due date is not a date (use 05-12-2026)")):
            if field in REQUIRED[kind] and not rec[field]:
                wrong.append(label)
        key = (rec["phone"], rec["loan_no"])
        if not wrong and key in seen:
            wrong.append("same mobile number and loan number as an earlier row")
        if wrong:
            problems.append(f"Row {number}: " + "; ".join(wrong))
        else:
            seen.add(key)
            good.append(rec)
    book.close()
    return good, problems


def create(name: str, kind: str, data: bytes) -> dict:
    """A new calling list from an Excel file. Numbers on the do-not-call list are kept but marked, never to be called."""
    name = " ".join(str(name or "").split())[:80]
    if not name:
        raise ValueError("Give the list a name.")
    good, problems = read_excel(data, kind)
    if not good:
        raise ValueError("No usable rows. " + " | ".join(problems[:5]))
    with _db(write=True) as con:
        cid = con.execute("INSERT INTO campaigns (name, kind, created_at) VALUES (?,?,?)", (name, kind, _now())).lastrowid
        blocked = {r["phone"] for r in con.execute("SELECT phone FROM do_not_call")}
        for rec in good:
            con.execute("INSERT INTO contacts (campaign_id,name,phone,loan_no,product,emi_amount,due_date,language,status,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (cid, rec["name"], rec["phone"], rec["loan_no"], rec["product"], rec["emi_amount"], rec["due_date"], rec["language"],
                         "do_not_call" if rec["phone"] in blocked else "pending", _now()))
    return {"id": cid, "added": len(good), "do_not_call": sum(r["phone"] in blocked for r in good), "problems": problems[:200], "problem_count": len(problems)}


def listing() -> list:
    with _db() as con:
        return [dict(r) for r in con.execute(
            "SELECT c.id, c.name, c.kind, c.created_at, COUNT(t.id) AS total, SUM(t.status='pending') AS pending, SUM(t.status='done') AS done, "
            "SUM(t.status='do_not_call') AS do_not_call FROM campaigns c LEFT JOIN contacts t ON t.campaign_id=c.id GROUP BY c.id ORDER BY c.id DESC")]


def block(phone: str) -> bool:
    """Never call this number again, in any list."""
    number = phone_of(phone)
    if not number:
        return False
    with _db(write=True) as con:
        con.execute("INSERT OR IGNORE INTO do_not_call (phone, added_at) VALUES (?,?)", (number, _now()))
        con.execute("UPDATE contacts SET status='do_not_call', updated_at=? WHERE phone=?", (_now(), number))
    return True


def next_contacts(campaign_id: int, how_many: int) -> list:
    """For a dialer later: hand out the next pending numbers, each to one caller only."""
    with _db(write=True) as con:
        rows = [dict(r) for r in con.execute("SELECT * FROM contacts WHERE campaign_id=? AND status='pending' ORDER BY id LIMIT ?", (campaign_id, max(0, how_many)))]
        con.executemany("UPDATE contacts SET status='calling', updated_at=? WHERE id=?", [(_now(), r["id"]) for r in rows])
    return rows


def record_result(contact_id: int, status: str, outcome: str = "", notes: str = "") -> None:
    if status not in STATUSES:
        raise ValueError("unknown status")
    with _db(write=True) as con:
        con.execute("UPDATE contacts SET status=?, outcome=?, notes=?, updated_at=? WHERE id=? AND status<>'do_not_call'", (status, outcome[:60], notes[:500], _now(), contact_id))


def _sheet(headings: list, rows: list, title: str) -> bytes:
    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = title
    sheet.append(headings)
    for row in rows:
        sheet.append(["'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v for v in row])          # typed text is never a formula
    for index, heading in enumerate(headings, 1):
        cell = sheet.cell(1, index)
        cell.font, cell.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F4E79")
        sheet.column_dimensions[get_column_letter(index)].width = max(14, len(heading) + 4)
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def export(campaign_id: int) -> bytes:
    with _db() as con:
        rows = [list(r) for r in con.execute("SELECT name, phone, loan_no, product, emi_amount, due_date, language, status, outcome, notes, updated_at "
                                             "FROM contacts WHERE campaign_id=? ORDER BY id", (campaign_id,))]
    return _sheet(["Name", "Mobile number", "Loan number", "Product", "EMI amount", "Due date", "Language", "Status", "Result", "Notes", "Last change"], rows, "Calling list")


def template(kind: str) -> bytes:
    """An empty Excel file with the right headings."""
    heads = ["Name", "Mobile number"] + (["Loan number", "Product", "EMI amount", "Due date"] if kind == "collection" else ["Loan number", "Product"]) + ["Language"]
    return _sheet(heads, [], "Customers")
