"""Customer details as an Excel file (owner's request, 2026-12-02): one row per saved call, newest first.

Reads the company data file (sheet 'enquiries'); changes nothing. The call recording text (transcript) is NOT included.
Opened only on Ria's own computer (see server.py), because this is customer data.
"""
import io
import json
import os
import re
import shutil
import tempfile
from datetime import datetime

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

# (heading in Excel, where it comes from): a column of the sheet, or a key inside details_json
COLUMNS = [
    ("Date and time", "started_at"), ("Name", "full_name"), ("Mobile number", "phone"), ("Loan type", "d:loan_type"), ("Loan amount (Rs)", "d:loan_amount"),
    ("Purpose", "d:loan_purpose"), ("Salaried / business", "d:employment_type"), ("Monthly income (Rs)", "d:monthly_income"), ("City", "d:city"),
    ("Time with current employer", "d:time_with_current_employer"), ("Business age", "d:business_vintage"), ("Business city", "d:business_city"),
    ("Existing loans", "d:existing_loans"), ("Existing loan amount (Rs)", "d:existing_loan_amount"), ("Existing EMI (Rs)", "d:existing_emi"),
    ("CIBIL score said", "d:cibil_score"), ("Best time to call back", "preferred_callback_time"), ("OK to be contacted", "consent_to_contact"),
    ("What they need", "reason"), ("Type of request", "category"), ("Form status", "status"), ("Needs checking", "needs_check"), ("Call length (s)", "duration_s"),
    ("Call ID", "call_id"),
]
USED = {c[2:] for _h, c in COLUMNS if c.startswith("d:")}
NUMBERS = {"d:loan_amount", "d:monthly_income", "d:existing_loan_amount", "d:existing_emi", "duration_s"}
STATUS = {"submitted": "Submitted", "partial": "Not submitted (from the call)"}


def safe(value):
    """Customer words never become an Excel formula: a leading = + - @ is made plain text."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") and not re.fullmatch(r"\+?\d[\d ]*", text) else text


def _rows(path: str) -> list:
    try:
        book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except (PermissionError, OSError):                                  # the file is being written: read a copy
        copy = os.path.join(tempfile.mkdtemp(), "copy.xlsx")
        shutil.copyfile(path, copy)
        book = openpyxl.load_workbook(copy, read_only=True, data_only=True)
    try:
        rows = book["enquiries"].iter_rows(values_only=True)
        head = list(next(rows))
        return [dict(zip(head, r)) for r in rows if any(v not in (None, "") for v in r)]
    except (KeyError, StopIteration):
        return []
    finally:
        book.close()


def _day(text: str):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date() if text else None
    except ValueError:
        raise ValueError("Dates must look like 2026-12-31")


def build(path: str, start: str = "", end: str = "", with_phone: bool = False, latest: bool = False) -> tuple:
    """(the .xlsx file as bytes, number of calls). start / end = "YYYY-MM-DD" (both included); with_phone = only calls where a mobile number was given;
    latest = only the most recent call (a call that was never submitted counts too, as long as the call took place)."""
    first, last = _day(start), _day(end)
    chosen = []
    for rec in _rows(path):
        when = str(rec.get("started_at") or "")[:10]
        try:
            day = datetime.strptime(when, "%Y-%m-%d").date()
        except ValueError:
            day = None
        if (first and (day is None or day < first)) or (last and (day is None or day > last)):
            continue
        if with_phone and not str(rec.get("phone") or "").strip():
            continue
        chosen.append(rec)
    chosen.sort(key=lambda r: str(r.get("started_at") or ""), reverse=True)
    if latest:
        chosen = chosen[:1]

    book = openpyxl.Workbook()
    sheet = book.active
    sheet.title = "Customers"
    sheet.append([h for h, _ in COLUMNS] + ["Other details"])
    for rec in chosen:
        try:
            details = json.loads(rec.get("details_json") or "{}")
            details = details if isinstance(details, dict) else {}
        except ValueError:
            details = {}
        row = []
        for _heading, src in COLUMNS:
            raw = details.get(src[2:]) if src.startswith("d:") else rec.get(src)
            if src == "status":
                raw = STATUS.get(str(raw), raw)
            if src in NUMBERS and isinstance(raw, (int, float)):
                row.append(raw)
            elif src in NUMBERS and str(raw or "").replace(",", "").strip().isdigit():
                row.append(int(str(raw).replace(",", "").strip()))
            else:
                row.append(safe(raw))
        other = "; ".join(f"{k}: {v}" for k, v in details.items() if k not in USED and v not in (None, "", [], {}))
        row.append(safe(other))
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E79")
        cell.alignment = Alignment(vertical="center", wrap_text=True)
    for index, (heading, _src) in enumerate(COLUMNS + [("Other details", "")], 1):
        sheet.column_dimensions[get_column_letter(index)].width = max(12, min(34, len(heading) + 4))
    phone_col = [h for h, _ in COLUMNS].index("Mobile number") + 1
    for row in sheet.iter_rows(min_row=2, min_col=phone_col, max_col=phone_col):
        row[0].number_format = "@"                                     # a mobile number stays a number-text, never 7.4E+09
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    note = book.create_sheet("About this file")
    note.append(["Made by Ria on " + datetime.now().strftime("%d %b %Y, %H:%M") + " from the saved calls."])
    note.append(["The latest call only." if latest else f"{len(chosen)} calls" + (f" from {start}" if start else "") + (f" to {end}" if end else "") + (", only those with a mobile number" if with_phone else "") + "."])
    note.append(["Details come from what the caller said and may be wrong; 'Needs checking' marks what Ria was unsure about. Calls made to test Ria are included."])
    note.append(["Customer data: keep this file private. The call recordings and their text are not included."])
    note.column_dimensions["A"].width = 120
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue(), len(chosen)
