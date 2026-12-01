"""The hard-clip list: saved caller sentences Ria may have heard wrong, for a person to listen to and correct.

It only READS the clips and calls already saved on this PC, whenever the page is opened, so the live call is not touched.
It teaches Ria nothing by itself. Corrections are kept in calls/hard_clips/ (never uploaded) as a test set for later.
A clip is listed because of a warning sign, not because it is surely wrong; a mistake that looks normal is not listed.
"""
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime

import numpy as np
import soundfile as sf

HERE = os.path.dirname(os.path.abspath(__file__))
CLIP_DIR = os.path.join(HERE, "calls", "stt_debug")                 # <time in ms>.wav = the caller's sound, .txt = what Ria heard
STORE_DIR = os.path.join(HERE, "calls", "hard_clips")
REVIEWS = os.path.join(STORE_DIR, "reviews.json")
STATUSES = ("correct", "wrong", "noise", "unsure")

NOT_UNDERSTOOD = ("समझ नहीं", "समझ में नहीं", "सुनाई नहीं")
UNSURE = ("पक्का नहीं पता",)
COMPLAINT = (r"\b(?:galat|maine\s+(?:aapse\s+)?(?:bola|kaha|puch\w*|poocha|bataya)|suna\s+nahi|sun\s+nahi\s+rah\w*|ye\s+nahi\s+(?:bola|kaha)|"
             r"yeh\s+nahi\s+(?:bola|kaha)|phir\s+se\s+sun\w*)\b")

_lock = threading.Lock()
_measured = {}                                                        # stamp -> (seconds, speech level, quiet level)


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\sऀ-ॿ]", " ", (text or "").lower()).split())


def _measure(stamp: str):
    if stamp not in _measured:
        audio, rate = sf.read(os.path.join(CLIP_DIR, stamp + ".wav"), dtype="float32")
        step = max(1, int(rate * 0.03))
        levels = np.array([np.sqrt(np.mean(audio[i:i + step] ** 2)) for i in range(0, max(1, len(audio) - step), step)])
        _measured[stamp] = (len(audio) / rate, float(np.percentile(levels, 85)), float(np.percentile(levels, 10)))
    return _measured[stamp]


def _calls(path: str) -> list:
    """The saved calls: (start in ms, end in ms, [(speaker, words)])."""
    try:
        import openpyxl

        book = openpyxl.load_workbook(path, read_only=True)
        rows = book["enquiries"].iter_rows(values_only=True)
        head = list(next(rows))
        out = []
        for row in rows:
            rec = dict(zip(head, row))
            if not rec.get("transcript") or not rec.get("started_at"):
                continue
            start = datetime.strptime(str(rec["started_at"])[:19], "%Y-%m-%d %H:%M:%S").timestamp() * 1000
            seconds = float(rec.get("duration_s") or 0) or 900
            lines = []
            for line in str(rec["transcript"]).splitlines():
                m = re.match(r"\s*(agent|caller)\s*:\s*(.*)", line, re.I)
                if m:
                    lines.append((m.group(1).lower(), m.group(2).strip()))
            out.append((start - 5000, start + (seconds + 30) * 1000, lines))
        book.close()
        return out
    except (OSError, KeyError, ValueError, StopIteration):
        return []                                                     # the list still works from the sound alone


def _question(reply: str) -> str:
    asks = [p for p in re.split(r"(?<=[।?!])\s+", reply or "") if p.endswith("?")]
    return asks[-1] if asks else ""


def _call_signs(heard: str, stamp_ms: int, calls: list) -> list:
    """Warning signs from what happened next in the call."""
    want = _norm(heard)
    for start, end, lines in calls:
        if not (start <= stamp_ms <= end):
            continue
        for i, (who, text) in enumerate(lines):
            if who != "caller" or not want or want not in _norm(text):
                continue
            before = next((t for w, t in reversed(lines[:i]) if w == "agent"), "")
            after = []
            for w, t in lines[i + 1:]:
                if w == "caller":
                    break
                after.append(t)
            reply = " ".join(after)
            following = next((t for w, t in lines[i + 1:] if w == "caller"), "")
            signs = []
            if any(p in reply for p in NOT_UNDERSTOOD):
                signs.append("Ria did not understand")
            elif any(p in reply for p in UNSURE):
                signs.append("Ria was not sure of the answer")
            if _question(before) and _question(before) == _question(reply):
                signs.append("Ria asked the same question again")
            if re.search(COMPLAINT, following.lower()):
                signs.append("the caller then said she got it wrong")
            return signs
    return []


def signs_for(heard: str, seconds: float, speech: float, quiet: float) -> list:
    """Warning signs from the sound and the words themselves."""
    if not heard.strip():
        return ["sound with no words heard"] if seconds >= 1.0 and speech >= 0.03 else []
    signs = []
    try:
        import stt

        if stt.loan_name_unclear(heard):
            signs.append("the loan name may be wrong")
    except (ImportError, AttributeError):
        pass
    if speech < 0.02:
        signs.append("very soft voice")
    elif quiet > 0 and speech / quiet < 4 and quiet > 0.008:
        signs.append("noisy sound")
    return signs


def reviews() -> dict:
    try:
        with open(REVIEWS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def listing(company_xlsx: str, show: str = "todo", limit: int = 30) -> dict:
    """show = "todo" (listed, not checked yet) or "done" (checked)."""
    done = reviews()
    counts = {s: sum(r.get("status") == s for r in done.values()) for s in STATUSES}
    out, waiting = [], 0
    if show == "done":
        out = [dict(r, stamp=k, when=_when(k), signs=r.get("signs", [])) for k, r in sorted(done.items(), reverse=True)][:limit]
    try:
        names = sorted((n[:-4] for n in os.listdir(CLIP_DIR) if re.fullmatch(r"\d+\.txt", n)), reverse=True)
    except OSError:
        names = []
    calls = _calls(company_xlsx)
    for stamp in names:
        if stamp in done:
            continue
        try:
            with open(os.path.join(CLIP_DIR, stamp + ".txt"), encoding="utf-8") as f:
                heard = f.read().strip()
            signs = _call_signs(heard, int(stamp), calls) + signs_for(heard, *_measure(stamp))
        except (OSError, RuntimeError, ValueError):
            continue
        if signs:
            waiting += 1
            if show == "todo" and len(out) < limit:
                out.append({"stamp": stamp, "when": _when(stamp), "heard": heard, "signs": signs})
    return {"clips": out, "waiting": waiting, "counts": counts, "checked": len(done)}


def _when(stamp: str) -> str:
    return datetime.fromtimestamp(int(stamp) / 1000).strftime("%d %b %Y, %H:%M:%S")


def audio_path(stamp: str):
    """The clip's sound file, or None. Only plain numbers are accepted, so no other file can be asked for."""
    if not re.fullmatch(r"\d{10,16}", stamp or ""):
        return None
    for folder in (CLIP_DIR, STORE_DIR):
        path = os.path.join(folder, stamp + ".wav")
        if os.path.isfile(path):
            return path
    return None


def save(stamp: str, status: str, said: str = "", signs=None) -> bool:
    """Keep one checked clip. "wrong" needs the words the caller really said."""
    path = audio_path(stamp)
    said = " ".join(str(said or "").split())[:500]
    if not path or status not in STATUSES or (status == "wrong" and not said):
        return False
    try:
        with open(os.path.join(CLIP_DIR, stamp + ".txt"), encoding="utf-8") as f:
            heard = f.read().strip()
    except OSError:
        heard = reviews().get(stamp, {}).get("heard", "")
    with _lock:
        os.makedirs(STORE_DIR, exist_ok=True)
        kept = os.path.join(STORE_DIR, stamp + ".wav")
        if os.path.abspath(path) != os.path.abspath(kept):
            shutil.copyfile(path, kept)                                # the test set stays even if old clips are cleared
        data = reviews()
        data[stamp] = {"status": status, "heard": heard, "said": said if status == "wrong" else heard if status == "correct" else "",
                       "signs": [str(s)[:80] for s in (signs or data.get(stamp, {}).get("signs", []))][:6], "checked_at": time.strftime("%Y-%m-%d %H:%M:%S")}
        tmp = REVIEWS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(tmp, REVIEWS)
    return True
