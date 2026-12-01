"""The customer can change anything at any time ("paanch lakh nahi, teen lakh chahiye"), and can ask who is calling (owner's request, 2026-11-28).

apply(flow, text) looks for a change to a detail that is ALREADY noted. It saves the new value and returns what Ria says,
or None when the sentence changes nothing (it is then handled as before). Nothing is guessed: no clear new value = she asks for it.
"""
import re

import ask

# ------------------------------------------------------------------ lines
CHANGED = {"loan_amount": "ठीक है जी, लोन की रकम बदलकर {v} रुपये कर दी है।", "monthly_income": "ठीक है जी, महीने की इनकम बदलकर {v} रुपये कर दी है।",
           "city": "ठीक है जी, आपका शहर बदलकर {v} कर दिया है।"}
RUNNING_LINE = "ठीक है जी, मैंने नोट कर लिया कि आपका एक लोन अभी चल रहा है।"
NO_RUNNING_LINE = "ठीक है जी, मैंने नोट कर लिया कि अभी कोई लोन नहीं चल रहा है।"
NAME_LINE = "ठीक है जी, आपका नाम बदलकर {v} कर दिया है।"
UPDATED_LINE = "ठीक है जी, मैंने आपकी जानकारी अपडेट कर दी है।"
SAME_AMOUNT = "जी, लोन की रकम {v} रुपये ही नोट है।"
NOTED_LINE = "ठीक है जी, नोट कर लिया।"
WHAT_TO_CHANGE = "जी बिल्कुल, बताइए, क्या बदलना है?"
NEW_VALUE = {"loan_amount": "जी बिल्कुल, नई रकम बता दीजिए।", "monthly_income": "जी बिल्कुल, सही इनकम बता दीजिए।", "city": "जी बिल्कुल, सही शहर का नाम बता दीजिए।",
             "loan_type": "जी बिल्कुल, कौन सा लोन रखना है, बता दीजिए।", "loan_purpose": "जी बिल्कुल, लोन किस काम के लिए है, बता दीजिए।",
             "full_name": "जी बिल्कुल, अपना सही नाम बता दीजिए।", "phone": "जी बिल्कुल, नया मोबाइल नंबर धीरे-धीरे बोलिए।"}
ANYTHING_ELSE = "और कुछ बदलना हो तो बताइए।"
WHO_LINE = "जी, मैं रिया बोल रही हूँ, लक्ष्मी इंडिया फाइनेंस लिमिटेड से।"
ASSISTANT_LINE = "जी, मैं इंसान या टेलीकॉलर नहीं, लक्ष्मी इंडिया फाइनेंस की ऑटोमेटेड असिस्टेंट हूँ।"

_CHANGE = r"\b(?:badal\w*|change\w*|chenj|update\w*|sudhar\w*|galat|galti|wrong|correct\s+kar\w*)\b|\bki\s+jag[ah]h?\b|बदल|गलत|ग़लत"
_NOT = r"(?:nahi|nahin|nai|nhi|नहीं)"
_AMOUNT_CUE = r"\b(?:loan|lone|rakam|raqam|amount|need|zaroorat|zarurat|jarurat|jaroorat|requirement)\b|\bkardo\b|\bkar\s*(?:do|dijiye|dena|dijiyega)\b|\bkariye\b|\bnahi\s+nahi\b|लोन"
_INCOME_CUE = r"\b(?:salary(?!\s+loan)|income|aamdani|kamai|kamaa?ta|kamaa?ti|kama\s+(?:leta|leti|lete)|tankh\w*|turnover)\b|इनकम|कमाई"
_OTHER_MONEY = r"\b(?:emi|kist|kisht|down\s*payment|kharch\w*|keemat|kimat|price|keemti|jama|bakaya|fee|charge|cibil|score)\b"
_ASKING = r"\?|\b(?:kya|kitn\w*|kaise|milega|milegi|mil\s+(?:sakta|sakti|jayega|jaega)|kab)\b"


def _has(pattern: str, low: str) -> bool:
    return re.search(pattern, low) is not None


def plain(text: str) -> str:
    """"teen lakh ka kar do teen lakh": that "do" belongs to "kar do", it is not the number two."""
    return re.sub(r"\b(kar|de|likh|rakh|badal)\s+do\b(?!\s+(?:lakh|laakh|lac|hazaar|hazar|hajar|crore|karod|sau|saal|mahine))", r"\1do", text, flags=re.I)


def amounts(text: str, minimum: int = 1000) -> list:
    """Every amount in the sentence as (value, refused): in "paanch lakh nahi teen lakh" the five is refused."""
    import flow

    low = plain(text.lower())
    word = r"(?:\d+(?:\.\d+)?|" + "|".join(sorted(map(re.escape, flow.NUM), key=len, reverse=True)) + r"|dedh|dhai|adhai|sava|sawa|saadhe|sadhe|paune)"
    unit = r"(?:lakh|laakh|lac|lacs|lakhs|crore|karod|cr|hazaar|hazar|hajar|thousand|sau|लाख|हज़ार|हजार|करोड़)"
    out = []
    for m in re.finditer(rf"(?<![a-z]){word}(?:\s+{word})?\s*(?<![a-z]){unit}(?![a-z])(?:\s+{word}\s+(?:hazaar|hazar|hajar|sau))?|\b\d{{4,8}}\b", low):
        value = flow.parse_amount(m.group(0), minimum=minimum)
        if value:
            after = low[m.end():]
            refused = re.match(rf"\s*(?:rupa?ye?\s+|rupees?\s+|ka\s+|ki\s+|ke\s+|wala\s+|waala\s+)*{_NOT}\b", after) is not None
            out.append((value, refused))
    return out


def wanted_amount(text: str):
    kept = [v for v, refused in amounts(text) if not refused]
    return kept[-1] if kept else None


def identity(text: str) -> list:
    """"aap kaun ho, kahan se bol rahe ho, call kyun kiya, AI ho ya telecaller?" -> the lines that answer each of these."""
    low = text.lower()
    out = []
    ai = _has(r"\b(?:ai|a\.i\.?|ay\s*aai|robot|machine|bot|computer|tele\s*-?\s*(?:caller|collar|kaller|color)|collar|caller|recording|insaan|insan|human|real\s+person|aadmi)\b", low) \
        and _has(r"\b(?:aap|tum|you)\b|\bho\b|\bho\s*\?", low) and _has(r"\b(?:ho|hain|hai|are\s+you)\b", low) and not _has(r"\b(?:loan|emi|branch|business|baat\s+kara\w*)\b", low)
    who = _has(r"\baap\s+(?:ho\s+)?(?:kaun|kon|kun)\b(?!\s*s[aei]\b)|\bho\s+(?:aap\s+)?(?:kaun|kon)\b|\b(?:kaun|kon)\s+(?:ho|hain|bol\s+rah\w*|baat\s+kar\s+rah\w*)\b|\bkahan\s+se\s+(?:bol|baat|call|phone)|\bkis\s+company\s+se\b|\bwho\s+(?:are\s+you|is\s+this)\b", low)
    why = _has(r"\b(?:call|phone|fon)\b[^.?]{0,25}\b(?:kyun|kyu|kyo|kyon|kis\s*liye)\b|\b(?:kyun|kyu|kyo|kyon|kis\s*liye)\b[^.?]{0,25}\b(?:call|phone|fon)\b|\bwhy\s+(?:did\s+you|are\s+you)\s+call", low)
    doing = _has(r"\bkya\s+kar\s+rah[ei]\s+ho\b", low)
    if _has(r"\b(?:md|ceo|cfo|director|chairman|owner|maalik|malik|manik|maanik)\b", low):
        who = False                     # "managing director kaun hain?" is not "who are you?"
    if who or doing or (ai and _has(r"\baap\s+(?:kaun|kon)\b", low)):
        out.append(WHO_LINE)
    if ai:
        out.append(ASSISTANT_LINE)
    if why:
        entry = __import__("replybank").entry("why_call")
        if entry:
            out.append(entry["reply"])
    elif doing:
        out.append("मेरा काम लोन की पूछताछ नोट करना और आपके सवालों में मदद करना है।")
    return out


# ------------------------------------------------------------------ a loan already running
_LOAN_WORD = r"\b(?:emi'?s?|e\s*m\s*i|kist|kisht|loan|lone)\b|ईएमआई|किस्त|लोन"
_RUNNING = r"\b(?:emi|loan)s?\s+(?:is\s+|are\s+)?(?:currently\s+|still\s+|also\s+|already\s+)?running\b|\brunning\s+(?:emi|loan)s?\b|\bi\s+(?:also\s+|already\s+)?have\s+(?:one|a|an|another|two|three)\s+(?:more\s+|other\s+)?(?:emi|loan)\b(?!\s+(?:question|query|doubt|requirement|need|request))|\bchal\s*(?:raha|rahi|rahe|rha|rhi)\b|\bchalu\b|\bpehle\s+se\b|\ble\s+rakh\w*\b|\bliya\s+hua\b|\b(?:emi|kist|loan)\s+(?:bhi|aur)\s+(?:hai|he)\b|\b(?:ek|do|teen)\s+(?:aur\s+)?(?:emi|loan|kist)\s+(?:bhi\s+)?(?:hai|he)\b|\bbhar\s+rah[aei]\b"
_NOT_RUNNING = r"\bno\s+(?:other\s+)?(?:emi|loan)s?\s+(?:is\s+|are\s+)?(?:currently\s+)?running\b|\b(?:emi|loan)s?\s+(?:is|are)\s+not\s+running\b|\bnot\s+running\s+any\b|\b(?:nahi|nahin|nai|nhi)\b[^.?]{0,14}\bchal|\bchal\w*\s+(?:nahi|nahin)\b|\b(?:emi|loan|kist)\s+(?:koi\s+)?(?:bhi\s+)?(?:nahi|nahin)\b|\bkoi\s+(?:bhi\s+)?(?:emi|loan|kist)\s+(?:nahi|nahin)\b|\b(?:band|khatam|poora|pura)\s+ho\s+(?:gaya|gayi|chuka|chuki)\b"
_NOT_A_LOAN_RUNNING = r"\b(?:process|application|apply|file|approval|baat|verification|enquiry|inquiry)\b"


def running_amounts(text: str, asked=None):
    """(amount of the running loan, its monthly EMI) as far as the sentence says them."""
    import flow

    low = plain(text.lower())
    total = monthly = None
    pieces = [p for p in re.split(r"[,.;]|\b(?:aur|and|lekin)\b", low) if p.strip()]
    for piece in pieces:
        found = [v for v, refused in amounts(piece, minimum=100) if not refused] or ([flow.parse_amount(piece, minimum=100)] if flow.parse_amount(piece, minimum=100) else [])
        if not found:
            continue
        value = found[-1]
        emi_words = _has(r"\b(?:emi'?s?|e\s*m\s*i|kist|kisht|mahine|mahina|monthly)\b", piece)
        loan_words = _has(r"\b(?:loan|lone|lakh|laakh|crore)\b", piece)
        if asked == "existing_emi" and value < 100000:
            monthly = value
        elif asked == "existing_loan_amount" and not (emi_words and value < 100000):
            total = value
        elif value >= 100000 or loan_words and not emi_words:
            total = value
        elif emi_words or value < 20000:
            monthly = value
        else:
            total = value
    return total, monthly


def _running_loan(f, low: str, question: bool):
    """"meri ek EMI chal rahi hai, batana bhool gaya": taken at any moment, even after "nahi" was said earlier."""
    asked = f.asked
    if asked in ("full_name", "existing_loans") or question:
        return None
    if asked in ("existing_emi", "existing_loan_amount"):
        # said again while she asks about that loan, with no figure: "haan note kar liya", and the same question
        if _has(_LOAN_WORD, low) and _has(_RUNNING, low) and not _has(_NOT_RUNNING, low) and not any(running_amounts(low, asked)):
            return f"{RUNNING_LINE} {f._question(asked)}"
        return None
    if not _has(_LOAN_WORD, low) or _has(_NOT_A_LOAN_RUNNING, low):
        return None
    if _has(_NOT_RUNNING, low):
        if f.v.get("existing_loans") != "yes":
            return None
        f.v["existing_loans"] = "no"
        for key in ("existing_emi", "existing_loan_amount"):
            f.v.pop(key, None)
            (f.call.form.get("details") or {}).pop(key, None)
        _save(f, "existing_loans", "no")
        return _then(f, NO_RUNNING_LINE)
    if not _has(_RUNNING, low) or _has(r"\b(?:chahiye|chaahiye|chahie|chaiye)\b", low) and not _has(r"\bchal", low):
        return None
    total, monthly = running_amounts(low)
    f.v["existing_loans"] = "yes"
    f.skipped.discard("existing_loans")
    details = {"existing_loans": "yes"}
    for key, value in (("existing_loan_amount", total), ("existing_emi", monthly)):
        if value:
            f.v[key] = value
            details[key] = value
            f.skipped.discard(key)
    if f.v.get("existing_emi") == 0:                      # "no EMI" noted earlier no longer holds
        f.v.pop("existing_emi", None)
    f._save(details=details)
    for slot in ("existing_loan_amount", "existing_emi"):
        if slot not in f.v and slot not in f.skipped:
            f.asked, f.done = slot, False                 # ask what is still missing; the form then goes on where it was
            return f"{RUNNING_LINE} {f._question(slot)}"
    return _then(f, RUNNING_LINE)


# ------------------------------------------------------------------ "Rohit ki jagah Gaurav likhiye"
def _instead(f, low: str):
    import flow

    m = re.search(r"^(.*?)\b(?:ki|ke)\s+(?:jagah|jagha|jaga|jageh|place\s+(?:pe|par))\s+(.*)$", low)
    if not m:
        return None
    old = " ".join(m.group(1).split()[-3:])
    new = re.sub(r"\b(?:likh\w*|kar\w*|rakh\w*|de|do|dijiye|dena|lijiye|lo|hona|chahiye|hai|he|please|plz|ji)\b.*$", "", m.group(2)).strip(" ,.")
    if not old or not new:
        return None
    for key in ("loan_amount", "monthly_income", "existing_loan_amount", "existing_emi"):
        value = flow.parse_amount(new, minimum=100)
        if key in f.v and value and flow.parse_amount(old, minimum=100) == f.v[key]:
            f.v[key] = value
            _save(f, key, value)
            if key == "loan_amount":
                f._sync_reason()
            return _then(f, CHANGED.get(key, UPDATED_LINE).format(v=value))
    if "city" in f.v:
        before, after = flow.parse_city(old, fuzzy=False), flow.parse_city(new, fuzzy=False) or flow.clean_place(new)
        if before and before == f.v["city"] and after:
            f.v["city"] = after
            _save(f, "city", after)
            f._sync_reason()
            return _then(f, CHANGED["city"].format(v=after))
    if "full_name" in f.v:
        parts = f.v["full_name"].split()
        olds = [w for w in re.findall(r"[a-z]+", old) if w in [p.lower() for p in parts]]
        words = flow._name_tokens(new)
        if olds and words:
            if len(words) == 1 and len(parts) > 1:
                name = " ".join(words[0].title() if p.lower() == olds[-1] else p for p in parts)
            else:
                name = " ".join(words).title()
            return _rename(f, name)
    return None


def _rename(f, name: str):
    import flow

    f.v["full_name"] = name
    _save(f, "full_name", name, detail=False)
    return _then(f, NAME_LINE.format(v=flow.devanagari_name(name)))


# somebody else's name is not the caller's
_OTHERS_NAME = r"\b(?:bete|beta|beti|wife|husband|papa|pitaji|pita|mummy|mata|bhai\s+ka|dost|company|branch|aapka|aap\s+ka|tumhara|father|mother|pati|patni|nominee|guarantor|dukaan|dukan|shop|firm)\b"


def _new_name(f, low: str, changing: bool):
    import flow

    if "full_name" not in f.v or f.asked == "full_name" or not _has(r"\b(?:naam|name)\b|नाम", low) or _has(_OTHERS_NAME, low):
        return None
    if _has(r"\b(?:kya|kyun|kyu|kaise)\b|\?", low):
        return None
    own = _has(r"\b(?:mera|meraa|sahi|asli|correct|my)\s+(?:(?:poora|pura|full)\s+)?(?:naam|name)\b|\b(?:naam|name)\s+(?:sahi|asli)\b", low)
    if not own and not changing:
        return None
    swapped = re.search(rf"\b(?:naam|name)\b(.*?)\b{_NOT}\b[\s,]*(.+)$", low)          # "mera naam Rohit nahi, Gaurav hai"
    names = []
    if swapped:
        words = flow._name_tokens(swapped.group(2))
        if words:
            names.append(" ".join(words).title())
    for clause in re.split(r"[,.;!]|\b(?:aur|lekin|maine|mene|mane|galti|galati|pehle|pahle|phle|us\s+time|use\s+time)\b", low):
        if re.search(r"\b(?:mera|meraa|sahi|asli|correct|my)\b.*\b(?:naam|name)\b|\b(?:naam|name)\b\s+(?:sahi|asli)", clause) and not re.search(rf"\b{_NOT}\b|\bgalat\b", clause):
            name = flow.parse_name(clause, strict=False)
            if name:
                names.append(name)
    for name in names:
        if name.lower() != f.v["full_name"].lower() and not set(name.lower().split()) & {"sahi", "galat", "asli", "likh", "change", "badal", "wrong"}:
            return _rename(f, name)
    if changing and not names:
        return _ask_new(f, "full_name")
    return None


# ------------------------------------------------------------------ changes
def _save(f, key, value, detail=True):
    if detail:
        f._save(details={key: value})
    else:
        f._save({key: value})


def _then(f, said: str) -> str:
    """After a change: back to where the call was. She does not lose the question she was on."""
    if f.done:
        return said + " " + ANYTHING_ELSE
    if f.asked == "phone_confirm" and f.phone_pending:
        return f"{said} आपका नंबर {f.phone_pending} है, क्या यह सही है?"
    if f.asked in (None, "amount_confirm"):
        return f._carry_on(said)
    if f.asked in f.v or f.asked in f.skipped:                     # the change also answered what she was asking
        return f._carry_on(said)
    question = f._question(f.asked)
    if f.asked == "consent" and f._name():
        question = f"{f._name()} जी, " + question
    return f"{said} {question}"


def _ask_new(f, slot: str) -> str:
    f.v.pop(slot, None)
    f.skipped.discard(slot)
    f.asked, f.done = slot, False
    if slot == "phone":
        f.phone_buf, f.phone_pending = "", None
        f.call.confirmed.discard("phone")
        f.call.form.pop("phone", None)
    return NEW_VALUE[slot]


def apply(f, text: str):
    import flow

    low = plain(text.lower())
    asked = f.asked
    if asked in ("full_name",) and "full_name" not in f.v:
        return None
    changing = _has(_CHANGE, low)
    question = _has(_ASKING, low) and not changing

    for rule in (lambda: _running_loan(f, low, question), lambda: _instead(f, low), lambda: _new_name(f, low, changing)):
        said = rule()
        if said is not None:
            return said

    # ---- loan amount
    new = wanted_amount(low)
    running = _has(r"\bchal\s*(?:raha|rahi|rahe|rha|rhi)\b|\bpehle\s+se\b|\bliya\s+hua\b|\bpuran[aei]\b|\bchalu\b", low) or asked == "existing_loans" and not (changing or _has(r"\bkardo\b|\bkar\s*(?:do|dijiye|dena)\b|\b(?:chahiye|chaahiye|chahie|chaiye)\b|\bnahi\b[^.?]{0,20}\b(?:lakh|hazaar)\b", low))
    if "loan_amount" in f.v and asked not in ("loan_amount", "existing_loan_amount") and new and not question and not running and not _has(_INCOME_CUE, low) and not _has(_OTHER_MONEY, low):
        cue = changing or _has(_AMOUNT_CUE, low) or (_has(r"\b(?:chahiye|chaahiye|chahie|chaiye)\b", low) and asked not in ("monthly_income", "existing_emi")) or asked == "amount_confirm" \
            or any(refused and value == f.v["loan_amount"] for value, refused in amounts(low))
        if cue:
            if new != f.v["loan_amount"]:
                f.v["loan_amount"] = new
                _save(f, "loan_amount", new)
                f._sync_reason()
                said = CHANGED["loan_amount"].format(v=new)
                if new >= 1_000_000:
                    f.asked = "amount_confirm"
                    return f"{said} क्या यह सही है?"
                return _then(f, said)
            other = _has(r"\b(?:instant|turant|jaldi|urgent|abhi|aaj|kal|din|document\w*|interest|byaaj|byaj|branch|time|kab)\b", low)   # they ask for something more
            if asked not in ("amount_confirm", "monthly_income", "existing_emi") and not other and not f.done:
                return _then(f, SAME_AMOUNT.format(v=new))
            return None

    # ---- monthly income
    if "monthly_income" in f.v and asked != "monthly_income" and new and not question and _has(_INCOME_CUE, low) and not _has(r"\bemi\b|\bkist\b", low):
        if new != f.v["monthly_income"]:
            f.v["monthly_income"] = new
            _save(f, "monthly_income", new)
            return _then(f, CHANGED["monthly_income"].format(v=new))

    # ---- what the loan is for: "yeh loan mujhe apne personal kaam ke liye chahiye"
    personal = _has(r"\bpersonal\s+(?:views?|use|kaam|reason|zaroorat|kharch)", low)              # "apne personal kaam ke liye" is a purpose, not a refusal
    at_phone = asked in ("phone", "phone_confirm") and len(flow.digits_from_speech(low)) >= 4
    if (asked not in ("loan_purpose", "loan_type", "full_name") and not at_phone or asked == "loan_purpose" and personal) and not question and _has(r"\b(?:loan|lone)\b", low) and _has(r"\b(?:ke|ki)\s+(?:liye|lie)\b", low):
        part = re.split(rf"\b{_NOT}\b", low)[-1]                    # "shaadi nahi, medical ke liye": what follows the "nahi" counts
        what = "personal use" if personal else next((name for source in (part, low) for name, pat in flow.PURPOSE_PATTERNS if re.search(pat, source)), None)
        if what and what != f.v.get("loan_purpose") and not _has(rf"\b{_NOT}\s+(?:bata|bta)", low):
            said = UPDATED_LINE if "loan_purpose" in f.v else NOTED_LINE
            f.v["loan_purpose"] = what
            f.skipped.discard("loan_purpose")
            _save(f, "loan_purpose", what)
            return _then(f, said)

    # ---- loan type: only when a change is clearly meant
    if "loan_type" in f.v and asked != "loan_type" and (changing or _has(rf"\b(?:loan|lone)\s+{_NOT}\b|\bkardo\b", low)) and not question:
        kinds = [m for m in re.finditer(rf"\b(personal|payday|pay\s*day|salary|home|business|vehicle|gold)\s+(?:loan|lone)\b(?!\s+{_NOT}\b)", low)]
        if kinds:
            kind = kinds[-1].group(1).replace(" ", "")
            if kind != f.v["loan_type"]:
                f.v["loan_type"] = kind
                _save(f, "loan_type", kind)
                f._sync_reason()
                return _then(f, UPDATED_LINE)

    # ---- the rest need a clear word of change
    correcting = changing or _has(rf"\b{_NOT}\s*,|\bactually\b|\bsorry\b", low)
    kept = re.split(rf"\b{_NOT}\b", low)[-1]                   # "Jaipur nahi, Ajmer": what follows the "nahi"
    if "city" in f.v and asked != "city" and correcting and _has(r"\b(?:city|shahar|sheher|shehar|reht[ai]|raht[ai]|rehne|rahne|gaon|gaanv)\b|शहर", low):
        city = flow.parse_city(kept, fuzzy=False) or flow.parse_city(low, fuzzy=False)
        if city and city != f.v["city"]:
            f.v["city"] = city
            _save(f, "city", city)
            f._sync_reason()
            return _then(f, CHANGED["city"].format(v=city))
    if "employment" in f.v and asked != "employment" and correcting and _has(r"\b(?:job|naukri|nokri|business|salary\s+wal\w*|dukaan|kheti)\b", low) and not _has(r"\b(?:loan|lone)\b", low):
        work = flow.parse_employment(kept, "employment")
        if work and work != f.v["employment"]:
            f.v["employment"] = work
            _save(f, "employment_type", work)
            return _then(f, UPDATED_LINE)
    if "work_tenure" in f.v and asked != "work_tenure" and correcting and _has(r"\b(?:saal|sal|mahine|mahina|year|month)\w*\b", low):
        years = flow.parse_duration_years(kept)
        if years is not None:
            value = f"{round(years * 12)} months" if years < 1 else f"{years:g} years"
            if value != f.v["work_tenure"]:
                f.v["work_tenure"] = value
                _save(f, "business_vintage" if f.v.get("employment") == "self-employed" else "time_with_current_employer", value)
                return _then(f, UPDATED_LINE)

    # ---- mobile number
    if asked not in ("phone", "phone_confirm") and "phone" in f.v and _has(r"\b(?:number|nambar|mobile|phone)\b|नंबर", low) \
            and (changing or _has(r"\b(?:doosra|dusra|naya|alag)\b", low)) and not _has(r"\bhelp\s*line|toll|office|branch|company\b", low):
        digits = flow.digits_from_speech(low)
        if len(digits) >= 10 and digits[-10] in "6789":
            f.v.pop("phone", None)
            f.call.confirmed.discard("phone")
            f._save({"phone": digits[-10:]})
            f.phone_pending, f.asked, f.done = digits[-10:], "phone_confirm", False
            return f"आपका नंबर {f.phone_pending} है, क्या यह सही है?"
        return _ask_new(f, "phone")

    # ---- "amount badalni hai" without the new value, or just "kuch change karna hai"
    if changing and not question and _has(r"\b(?:karn[aie]|karo|kar\s*do|kardo|karwa\w*|karva\w*|chahiye|hai|he|dena|dijiye|likh\w*)\b", low):
        for slot, words in (("loan_amount", r"\b(?:amount|rakam|raqam)\b"), ("monthly_income", r"\b(?:income|salary|kamai)\b"), ("city", r"\b(?:city|shahar|sheher|shehar)\b"),
                            ("loan_purpose", r"\b(?:purpose|wajah)\b"), ("loan_type", r"\bloan\s+(?:ka\s+)?(?:type|prakar)\b")):
            if slot in f.v and _has(words, low) and not new:
                return _ask_new(f, slot)
        if _has(r"\b(?:detail\w*|jaa?n?kaa?ri|information|form|entry|data|kuch|kuchh|cheez)\b|जानकारी", low) and len(low.split()) <= 14 and not new:
            f.paused = True
            return WHAT_TO_CHANGE
    if _has(r"\b(?:jo|pehle|pahle)\b.{0,40}\b(?:bola|boli|bataya|batayi|likhwaya|likhaya|kaha)\b.{0,30}\b(?:galat|galti|wrong)\b", low) and not new and len(low.split()) <= 16:
        f.paused = True
        return WHAT_TO_CHANGE
    return None


def all_lines() -> list:
    return [RUNNING_LINE, NO_RUNNING_LINE, UPDATED_LINE, NOTED_LINE, WHAT_TO_CHANGE, ANYTHING_ELSE, WHO_LINE, ASSISTANT_LINE] + list(NEW_VALUE.values())
