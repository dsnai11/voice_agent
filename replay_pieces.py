"""Which sentences would Ria say if the saved calls happened again? Writes them to a file so the server can prepare their voice in advance.

  python replay_pieces.py <company_data.xlsx with the saved calls> <output .json>

Only READS the saved calls. The replies are made by the reply rules alone (no language model, no voice). Nothing is saved to the company data:
the caller's own data file is a throwaway one. The output (local only, never uploaded) is the list of spoken pieces, most common first.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC, OUT = sys.argv[1], sys.argv[2]
os.environ["COMPANY_XLSX"] = os.path.join(tempfile.mkdtemp(), "throwaway.xlsx")      # whatever the replay saves goes here, not into the company data
os.environ.setdefault("CLASSIFIER", "0")
os.environ["FREE_LLM"] = "0"
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:9/v1"                                 # no language model is used or waited for
os.environ.setdefault("LLM_MODEL", "none")
sys.path.insert(0, HERE)
import openpyxl  # noqa: E402

import brain  # noqa: E402
import unsaid  # noqa: E402
import voice  # noqa: E402

pieces = {}
book = openpyxl.load_workbook(SRC, read_only=True)
rows = book["enquiries"].iter_rows(values_only=True)
head = list(next(rows))
col = head.index("transcript")
calls = 0
for row in rows:
    text = row[col] if col < len(row) else None
    if not text:
        continue
    lines = [m.group(1).strip() for line in str(text).splitlines() if (m := re.match(r"\s*caller\s*:\s*(.+)", line, re.I))]
    if not lines:
        continue
    calls += 1
    call = brain.Call("enquiry", on_form=lambda *a: None)
    with contextlib.redirect_stdout(io.StringIO()):
        try:
            call.start_with("नमस्ते")
            for line in lines:
                if call.finished:
                    break
                reply = call.flow.handle(line)                  # the reply rules only; None would mean "ask the language model": skipped
                if reply is None:
                    continue
                for piece in voice.split_sentences(unsaid.clean(reply)):
                    pieces[piece] = pieces.get(piece, 0) + 1
        except Exception:
            continue                                            # one odd call never stops the others
book.close()
ordered = [p for p, _ in sorted(pieces.items(), key=lambda kv: -kv[1])][:1500]
with open(OUT, "w", encoding="utf-8") as f:
    json.dump({"calls": calls, "pieces": ordered}, f, ensure_ascii=False)
print(f"replayed {calls} saved calls: {len(pieces)} different spoken pieces", flush=True)
