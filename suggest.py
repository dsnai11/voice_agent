"""After a call, the local model looks at what Ria could not answer and SUGGESTS one of the owner-approved answers (or none).
It never writes an answer of its own, and nothing is used until the owner approves it on /suggest (this PC only)."""
import json
import os
import re
import urllib.request

import learner

BASE = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
MODEL = os.environ.get("LLM_MODEL", "qwen2.5:7b")


def _entries() -> dict:
    import replybank
    with open(replybank.BANK_PATH, encoding="utf-8") as f:
        return {e["id"]: e for e in json.load(f)["entries"] if e["id"] not in learner.NEVER}


def _ask_model(prompt: str) -> str:
    if not re.match(r"http://(localhost|127\.0\.0\.1)[:/]", BASE):          # customers' words never leave this PC
        return ""
    body = json.dumps({"model": MODEL, "temperature": 0, "max_tokens": 30, "messages": [{"role": "user", "content": prompt}]}).encode()
    request = urllib.request.Request(BASE.rstrip("/") + "/chat/completions", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)["choices"][0]["message"]["content"]


def choose(said: str, ask=_ask_model) -> str:
    """The id of the approved answer that fits, or "" when none does."""
    entries = _entries()
    topics = "\n".join(f"{i}: {e.get('topic', '')}" for i, e in entries.items())
    out = ask(f"A caller of a loan company said (Hinglish): \"{said}\"\nTopics:\n{topics}\n\nReply with only the id of the topic the caller is clearly asking about. "
              "If no topic clearly fits, or the words are unclear, reply NONE.")
    word = (out or "").strip().strip("`\"'. ").split(":")[0]
    import replybank
    # second sign: her own word-matching must find that answer too (the model alone called "mausam kaisa hai" a fraud question)
    return word if word in entries and word in [m["id"] for m in replybank.match(said, 5)] else ""


def _read(path: str, name: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {name: []}


def _write(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".writing", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".writing", path)


def run(ask=_ask_model, limit: int = 10) -> int:
    """Thinks about the sentences not looked at yet. Returns how many were looked at."""
    todo = [e["key"] for e in _read(learner.OPEN_PATH, "unanswered")["unanswered"] if "suggest" not in e][:limit]
    done = 0
    for k in todo:
        said = next((e["said"] for e in _read(learner.OPEN_PATH, "unanswered")["unanswered"] if e["key"] == k), "")
        picked = choose(said, ask)                      # slow: done outside the lock
        with learner._lock:
            data = _read(learner.OPEN_PATH, "unanswered")
            for e in data["unanswered"]:
                if e["key"] == k:
                    e["suggest"] = picked
                    done += 1
            _write(learner.OPEN_PATH, data)
    return done


def listing() -> list:
    entries = _entries()
    return [{"key": e["key"], "said": e["said"], "answer": e.get("suggest") or "", "reply": entries.get(e.get("suggest"), {}).get("reply", ""),
             "looked": "suggest" in e} for e in _read(learner.OPEN_PATH, "unanswered")["unanswered"] if not e.get("decided")]


def decide(key: str, approve: bool) -> bool:
    with learner._lock:
        data = _read(learner.OPEN_PATH, "unanswered")
        item = next((e for e in data["unanswered"] if e["key"] == key and not e.get("decided")), None)
        if not item or (approve and item.get("suggest") not in _entries()):
            return False
        if approve:
            learned = _read(learner.PATH, "learned")
            learned["learned"] = [x for x in learned["learned"] if x["key"] != key] + [{"key": key, "said": item["said"], "answer": item["suggest"], "call": "approved by owner"}]
            _write(learner.PATH, learned)
        item["decided"] = "approved" if approve else "rejected"
        _write(learner.OPEN_PATH, data)
        return True
