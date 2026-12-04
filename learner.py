"""Ria learns from finished calls by herself (owner's request, 2026-12-04). Runs on this computer only; nothing needs to be submitted.

WHAT she learns: that a sentence she did not understand means the same as one of the OWNER-APPROVED answers.
WHAT she never does: make new answers, facts, rates or promises from what customers say; learn from names or numbers; learn anything that ends a call.

How she knows what the customer meant, without a person: she failed on a sentence ("I did not understand" / "not sure"), the customer then said it
another way (sharing words), and THAT got an approved answer. It is used only when a second, separate sign agrees: her own answer bank already puts that
same answer first for the sentence she failed on (a near miss). A caller saying something else next is not enough: tried on the saved calls, that alone
would have taught her that "company ke shares kitne ke hain" is the interest-rate question. A learned sentence is matched only as itself (same words,
apart from fillers), so it cannot spread to other questions. Everything learned is listed in knowledge/learned.json (local; delete a line to forget it).
LEARNING=0 turns it off.
"""
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("LEARNED_PATH") or os.path.join(HERE, "knowledge", "learned.json")
ON = os.environ.get("LEARNING", "1") == "1"
# never learned: anything that ends a call, stops calling, or only chats
NEVER = {"busy_callback", "stop_calling", "not_interested", "not_understood", "not_heard", "off_topic", "small_talk", "more_to_discuss", "wrong_number", "abusive", "her_name", "what_doing", "status_check"}
FAILED = ("समझ नहीं", "समझ में नहीं", "पक्का नहीं पता", "सुनाई नहीं")
FILLERS = set("ji jee haan han ha sir madam maam bhai bhaiya please plz to toh na hai hain he ho the tha thi ka ki ke ko se me mein main aur yeh ye woh wo vo accha achha acha ok okay hello bolo boliye batao bataiye bataye aap mujhe mera meri hum humko".split())
_lock = threading.Lock()
_cache = [None, {}]                       # (file time, {key: reply id})


def key(text: str) -> str:
    words = [w for w in re.findall(r"[a-zऀ-ॿ]+", str(text).lower()) if w not in FILLERS]
    return " ".join(sorted(set(words)))


def teachable(text: str, names: set = frozenset()) -> bool:
    low = str(text).lower()
    words = key(low).split()
    return bool(2 <= len(words) <= 10 and len(low.split()) <= 16 and not re.search(r"\d|\b(?:lakh|laakh|hazaar|hazar|crore|rupaye|rupees)\b|लाख|हज़ार", low) and not (set(words) & names)
                and not re.search(r"\b(?:naam|name|number|mobile|pata|address|otp|pin|password|nahi chahiye|band karo|mat karo|bye)\b", low))


def load() -> dict:
    try:
        stamp = os.path.getmtime(PATH)
    except OSError:
        return {}
    if _cache[0] != stamp:
        try:
            with open(PATH, encoding="utf-8") as f:
                _cache[1] = {e["key"]: e["answer"] for e in json.load(f)["learned"]}
            _cache[0] = stamp
        except (OSError, ValueError, KeyError, TypeError):
            return {}
    return _cache[1]


def lookup(text: str) -> str:
    """The approved reply for a sentence she has learned, or ""."""
    if not ON:
        return ""
    reply_id = load().get(key(text))
    if not reply_id or reply_id in NEVER:
        return ""
    import replybank
    entry = replybank.entry(reply_id)
    return entry["reply"] if entry else ""


def _answer_ids() -> dict:
    """approved reply text -> its id (the start of the text, since she may drop a trailing question)."""
    import replybank
    import unsaid
    out = {}
    for entry, _ in replybank.load().rows:
        if entry["id"] not in NEVER:
            for said in (entry["reply"], unsaid.clean(entry["reply"])):          # calls hold what was spoken
                out.setdefault(said.split("।")[0].strip(), entry["id"])
    return out


def pairs(lines: list) -> list:
    """lines = [(who, words)] of one call. Returns [(the sentence she failed on, reply id the rephrasing got)]."""
    starts = _answer_ids()
    out = []
    turns, current = [], None
    for who, words in lines:
        if who == "caller":
            current = [words, ""]
            turns.append(current)
        elif current is not None:
            current[1] += " " + words
    for (said, reply), (again, reply2) in zip(turns, turns[1:]):
        if not any(f in reply for f in FAILED) or any(f in reply2 for f in FAILED):
            continue
        shared = set(key(said).split()) & set(key(again).split())
        if not shared:
            continue                                     # a different subject, not the same question said again
        hit = next((i for start, i in starts.items() if len(start) > 12 and start in reply2), None)
        if hit:
            out.append((said, hit))
    return out


def learn(calls: list) -> dict:
    """calls = [(call id, [(who, words)], caller's name)]. Adds what is safe to knowledge/learned.json. Returns {"added": [...], "seen": n}."""
    if not ON:
        return {"added": [], "seen": 0}
    import replybank
    with _lock:
        try:
            with open(PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {"learned": []}
        known = {e["key"] for e in data["learned"]}
        added, seen = [], 0
        for call_id, lines, name in calls:
            names = set(key(name or "").split())
            for said, reply_id in pairs(lines):
                seen += 1
                k = key(said)
                if k in known or not teachable(said, names):
                    continue
                best = replybank.match(said)[:1]
                if best and best[0]["id"] == reply_id and best[0]["score"] >= 0.5:          # the second sign: a near miss of that very answer
                    data["learned"].append({"key": k, "said": said[:160], "answer": reply_id, "call": call_id})
                    known.add(k)
                    added.append((said, reply_id))
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        with open(PATH + ".writing", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        os.replace(PATH + ".writing", PATH)
        return {"added": added, "seen": seen}


# what she could not answer, in any kind of call: kept on this PC for the owner to approve answers for. Never used by itself.
OPEN_PATH = os.environ.get("UNANSWERED_PATH") or os.path.join(os.path.dirname(PATH), "unanswered.json")
NO_ANSWER = FAILED + ("इसकी सही जानकारी हमारी टीम",)


def note_unanswered(lines: list, name: str = "") -> int:
    """Adds the caller's sentences that got no real answer (names, numbers and amounts left out). Returns how many were new."""
    if not ON:
        return 0
    names = set(key(name or "").split())
    failed, said = [], None
    for who, words in lines:
        if who == "caller":
            said = words
        elif said and any(f in words for f in NO_ANSWER):
            if teachable(said, names):
                failed.append(said)
            said = None
    if not failed:
        return 0
    with _lock:
        try:
            with open(OPEN_PATH, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            data = {"unanswered": []}
        known = {e["key"] for e in data["unanswered"]}
        new = 0
        for text in failed:
            if key(text) not in known:
                data["unanswered"].append({"key": key(text), "said": text[:160]})
                known.add(key(text))
                new += 1
        if new:
            os.makedirs(os.path.dirname(OPEN_PATH), exist_ok=True)
            with open(OPEN_PATH + ".writing", "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(OPEN_PATH + ".writing", OPEN_PATH)
        return new


def calls_from(xlsx: str, newest: int = 0) -> list:
    """The saved calls of the company data file, as learn() wants them."""
    import openpyxl
    book = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    try:
        rows = book["enquiries"].iter_rows(values_only=True)
        head = list(next(rows))
        out = []
        for row in rows:
            rec = dict(zip(head, row))
            lines = [(m.group(1).lower(), m.group(2).strip()) for line in str(rec.get("transcript") or "").splitlines()
                     if (m := re.match(r"\s*(agent|caller)\s*:\s*(.*)", line, re.I))]
            if lines:
                out.append((str(rec.get("call_id")), lines, str(rec.get("full_name") or "")))
        return out[-newest:] if newest else out
    finally:
        book.close()
