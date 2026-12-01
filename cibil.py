"""The customer says their CIBIL score: Ria compares it with the website's figure for that loan, says so, and the call goes on.

Owner's request (2026-11-30): never cut the call over a score; say whether it meets the policy figure and why.
The website says "650+ preferred" for most loans ("700+ preferred" for business) and "minimum 650+" only for the used commercial
vehicle loan. So she says "below the preferred figure" where it is a preference and "does not meet this condition" only where it is a
minimum. She never says a loan is approved or refused: that is the team's decision.
"""
import re

import eligibility

# loan -> (score, True when the website calls it a minimum rather than a preference)
POLICY = {"personal": (650, False), "lap": (650, False), "construction": (650, False), "business": (700, False), "vehicle": (650, True)}

SCORE_LINE = "जी, आपका सिबिल स्कोर {s} है।"
MEETS_PREFERRED = "{name} के लिए {t} या उससे ऊपर का स्कोर बेहतर माना जाता है, इसलिए स्कोर की ये शर्त आप पूरी करते हैं।"
BELOW_PREFERRED = "{name} के लिए {t} या उससे ऊपर का स्कोर बेहतर माना जाता है, और आपका स्कोर इससे कम है, इसलिए पॉलिसी के हिसाब से अभी आपका स्कोर इस मानक पर नहीं आता।"
MEETS_MINIMUM = "{name} के लिए कम से कम {t} का स्कोर चाहिए, इसलिए स्कोर की ये शर्त आप पूरी करते हैं।"
BELOW_MINIMUM = "{name} के लिए कम से कम {t} का स्कोर चाहिए, इसलिए अभी आप पॉलिसी की ये शर्त पूरी नहीं करते।"
NOTED_LINE = "जी, आपका सिबिल स्कोर {s} नोट कर लिया है।"
NO_RULE_LINE = "इस लोन के लिए स्कोर की पक्की शर्त टीम बताएगी।"
ASK_SCORE_LINE = "आपका सिबिल स्कोर कितना है, पता हो तो बता दीजिए।"

# the figure for each loan, said when the customer asks (as on the website's eligibility boxes)
REQUIRE = {
    "personal": "पर्सनल लोन के लिए छह सौ पचास या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।",
    "lap": "प्रॉपर्टी के बदले लोन के लिए छह सौ पचास या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।",
    "construction": "कंस्ट्रक्शन लोन के लिए छह सौ पचास या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।",
    "vehicle": "पुरानी कमर्शियल गाड़ी के लोन के लिए कम से कम छह सौ पचास का सिबिल स्कोर चाहिए।",
    "business": "बिज़नेस लोन के लिए सात सौ या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।",
    "term": "टर्म लोन आम ग्राहकों के लिए नहीं है, इसकी पात्रता कंपनी की अंदरूनी क्रेडिट जाँच पर निर्भर करती है।"
}
ALL_LINES = [
    "हर लोन के लिए सिबिल की शर्त अलग है।",
    "पर्सनल, प्रॉपर्टी के बदले और कंस्ट्रक्शन लोन के लिए छह सौ पचास या उससे ऊपर का स्कोर बेहतर माना जाता है।",
    "पुरानी कमर्शियल गाड़ी के लोन के लिए कम से कम छह सौ पचास का सिबिल स्कोर चाहिए।",
    "बिज़नेस लोन के लिए सात सौ या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।"
]
UNPUBLISHED_LINE = "इस लोन के लिए सिबिल स्कोर की पक्की शर्त मेरे पास नहीं है, टीम बताएगी।"
ALL_MEET = "पर्सनल, प्रॉपर्टी के बदले, कंस्ट्रक्शन, पुरानी कमर्शियल गाड़ी और बिज़नेस लोन, सभी के बताए गए स्कोर को आप पूरा करते हैं।"
MID_MEET = "पर्सनल, प्रॉपर्टी के बदले, कंस्ट्रक्शन और पुरानी कमर्शियल गाड़ी के लोन के बताए गए स्कोर को आप पूरा करते हैं।"
MID_BUSINESS = "बिज़नेस लोन के लिए सात सौ या उससे ऊपर का स्कोर बेहतर माना जाता है, और आपका स्कोर इससे कम है।"
LOW_ALL = [
    "पर्सनल, प्रॉपर्टी के बदले और कंस्ट्रक्शन लोन के लिए छह सौ पचास या उससे ऊपर का स्कोर बेहतर माना जाता है, और आपका स्कोर इससे कम है।",
    "पुरानी कमर्शियल गाड़ी के लोन के लिए कम से कम छह सौ पचास चाहिए, इसलिए अभी आप उसकी ये शर्त पूरी नहीं करते।",
    "बिज़नेस लोन के लिए सात सौ या उससे ऊपर का स्कोर बेहतर माना जाता है।"
]

_SCORE_WORD = r"\b(?:cibil|sibil|sivil|sybil|civil\s+(?:score|scor|skor|is|hai)|credit\s+score|score|skor)\b|सिबिल"
_MINE = r"\b(?:mera|meri|mere|apna|apni|hamara|my|i\s+have|mine)\b"
_REQUIREMENT = r"\b(?:chahiye|chaahiye|chahie|hona|honi|zaroori|jaruri|required|minimum|needed|lagta|lagega)\b"
_NO_HISTORY = (r"\b(?:pehla|pahla|phla|first|1st)\s+(?:hi\s+)?(?:loan|lone|time|baar)\b|\b(?:loan|lone)\s+(?:pehli|pahli)\s+baar\b|\b(?:pehli|pahli)\s+baar\b.{0,20}\bloan\b"
               r"|\b(?:cibil|sibil|civil|credit|score)\b.{0,35}\b(?:bana\s+hi\s+nahi|nahi\s+bana|kuch\s+(?:bhi\s+)?nahi|hai\s+hi\s+nahi|zero\s+hai)\b|\bno\s+(?:cibil|credit)\s+(?:score|history)\b")
_LOW_NO_NUMBER = r"\b(?:cibil|sibil|civil|score)\b.{0,25}\b(?:kam|kharab|kharaab|low|kamzor|bekar|down|bad)\b|\b(?:low|bad|poor)\s+(?:cibil|credit)\b"


_ENGLISH = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
            "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}


def _number(low: str):
    """A CIBIL score (300-900) in digits or in words ("saat sau bees", "saade chhe sau", "six hundred and fifty"), else None.
    The whole number is read: "chhe sau pachas" is 650, never 600."""
    import flow

    found = [int(n) for n in re.findall(r"(?<!\d)([3-8]\d\d|900)(?!\d)", low)]
    if found:
        return found[-1]
    words = re.findall(r"[a-z]+|\d+", low)
    values = []
    for i, w in enumerate(words):
        if w not in ("sau", "so", "saw", "sou", "hundred") or i == 0:
            continue
        table = _ENGLISH if w == "hundred" else flow.NUM
        head = table.get(words[i - 1])
        if not isinstance(head, int) or not 3 <= head <= 9:
            continue
        value = head * 100
        if i >= 2 and words[i - 2] in ("saade", "sade", "saadhe", "sadhe"):
            value += 50
        rest = words[i + 1:]
        if rest[:1] in (["and"], ["aur"]):
            rest = rest[1:]
        if rest:
            tail = table.get(rest[0])
            if isinstance(tail, int) and 1 <= tail <= 99:
                if w == "hundred" and tail >= 20 and len(rest) > 1 and 1 <= table.get(rest[1], 0) <= 9:
                    tail += table[rest[1]]                       # "seven hundred twenty five"
                value += tail
        if 300 <= value <= 900:
            values.append(value)
    return values[-1] if values else None


def stated(text: str, waiting: bool = False):
    """What the customer says about THEIR score: ("score", n, bound) / ("no_history",) / ("low",) / None.
    bound is "below" for "650 se kam", "above" for "700 se upar", else "". `waiting`: she has just asked for the number."""
    low = re.sub(r"\s+", " ", text.lower())
    mentions = re.search(_SCORE_WORD, low) is not None
    if re.search(_NO_HISTORY, low) and _number(low) is None and not re.search(r"\?|\bmilega\b|\bkya\s+(?:hoga|karna)\b", low):
        return ("no_history",)
    if not mentions and not waiting:
        return None
    number = _number(low)
    if number is None:
        return ("low",) if mentions and re.search(_LOW_NO_NUMBER, low) and re.search(_MINE, low) else None
    if re.search(_REQUIREMENT, low) and not re.search(_MINE, low):           # "business loan ke liye 700 chahiye kya?" asks about the rule
        return None
    if re.search(r"\b(?:lakh|laakh|hazaar|hazar|rupaye|rupye|salary|income|emi)\b", low) and not mentions:
        return None
    bound = "below" if re.search(r"\b(?:se\s+(?:kam|niche|neeche)|below|under|less\s+than)\b", low) else \
        "above" if re.search(r"\b(?:se\s+(?:upar|uppar|zyada|jyada|adhik)|above|over|more\s+than|plus)\b|\d\+", low) else ""
    return ("score", number, bound)


def product(text: str, loan_type):
    """The loan the CIBIL question is about: the one named in the sentence, else the one the customer chose.
    "all" = none chosen yet (or "home loan", which may be construction or against property); "" = no published figure (payday, salary, gold)."""
    named = eligibility.product_of(text)
    if re.search(r"\b(?:sab|sabhi|saare|sare|har|alag|all|each|every)\b", text.lower()) and not named:
        return "all"
    if named:
        return named
    if loan_type == "property":
        return "lap"
    if loan_type in ("personal", "business", "vehicle", "construction"):
        return loan_type
    return "all" if loan_type in (None, "", "home") else ""


def requirement_lines(name_of_loan: str) -> list:
    if name_of_loan == "all":
        return list(ALL_LINES)
    return [REQUIRE.get(name_of_loan, UNPUBLISHED_LINE)] + ([eligibility.TEAM] if name_of_loan in POLICY else [])


_ASKS_RULE = (r"\b(?:cibil|sibil|civil|credit\s+score|score)\b.{0,60}\b(?:kitn\w*|chahiye|chaiye|hona|honi|zaroori|jaruri|minimum|required|requirement|criteria|lagta|lagega|needed|alag)\b"
              r"|\b(?:kitn\w*|minimum|what|which|how\s+much)\b.{0,45}\b(?:cibil|sibil|civil\s+score|credit\s+score)\b")
_OTHER_CIBIL = r"\b(?:badha\w*|sudhar\w*|improve|theek\s+kar\w*|free|check\w*|dekh\w*|kya\s+hota|kya\s+hai|matlab|kaise|report|kharab|kam\s+hai|low|bad|poor|improve|increase)\b"


SHORT_LOW, SHORT_RULE = 7, 13      # words: longer sentences hold other questions too, and the usual reading answers all of them


def asks_requirement(text: str) -> bool:
    """"CIBIL score kitna chahiye?", "sab loan ka CIBIL batao": a question about the rule, not about their own score."""
    low = text.lower()
    if len(low.split()) > SHORT_RULE and re.search(r"\b(?:late|bounce\w*|miss\w*|kam|down|kharab|dhaba|kirana|chhota|concern|pehle)\b", low):
        return False                     # a long account of their own trouble: the usual reading answers all of it
    if re.search(_OTHER_CIBIL, low) or re.search(r"\b(?:mera|meri|my)\b.{0,25}\b(?:score|cibil)\b.{0,15}\b(?:kitna|kya)\s+(?:hai|he)\b", low) or _number(low) is not None and re.search(_MINE, low):
        return False
    return re.search(_ASKS_RULE, low) is not None or re.search(r"\b(?:sab|sabhi|har|all|each|every)\b.{0,30}\b(?:cibil|sibil|score)\b", low) is not None


def unclear(score: int, bound: str, name_of_loan: str) -> bool:
    """"700 se kam hai" does not say whether it is below 650: no comparison, the saved CIBIL answer is given."""
    need = POLICY.get(name_of_loan, (0, False))[0]
    return bool(need) and (bound == "below" and score > need or bound == "above" and score < need)


def compare(score: int, bound: str, name_of_loan: str) -> list:
    """The lines for this score against the policy figure of that loan."""
    if name_of_loan == "all":                       # no loan chosen yet: what this score means for each kind
        verdict = [ALL_MEET] if score >= 700 else [MID_MEET, MID_BUSINESS] if score >= 650 else list(LOW_ALL)
        return [SCORE_LINE.format(s=score), ALL_LINES[0]] + verdict + [eligibility.TEAM]
    rule = POLICY.get(name_of_loan)
    if not rule:
        return [NOTED_LINE.format(s=score), NO_RULE_LINE]
    need, minimum = rule
    if bound == "below" and score > need or bound == "above" and score < need:
        return [NOTED_LINE.format(s=score), NO_RULE_LINE]                 # "700 se kam" does not say whether it is below 650
    meets = score >= need and bound != "below"
    line = (MEETS_MINIMUM if meets else BELOW_MINIMUM) if minimum else (MEETS_PREFERRED if meets else BELOW_PREFERRED)
    return [SCORE_LINE.format(s=score), line.format(name=eligibility.FACTS[name_of_loan]["name"], t=need), eligibility.TEAM]


def all_lines() -> list:
    return list(dict.fromkeys([NO_RULE_LINE, ASK_SCORE_LINE, UNPUBLISHED_LINE, ALL_MEET, MID_MEET, MID_BUSINESS] + list(REQUIRE.values()) + ALL_LINES + LOW_ALL))
