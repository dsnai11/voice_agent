"""Who can get which loan, from the company website's eligibility boxes (screenshots given by the owner, 2026-11-30).

Only what those boxes say. She never says a loan will be approved. Payday and salary loans have no published terms: nothing here.
answer(text, loan_type) gives (lines in Hindi) or None when the sentence is not an eligibility question.
"""
import re

TEAM = "आख़िरी फ़ैसला टीम आपकी प्रोफ़ाइल देखकर करती है।"

AGE_BOTH = "सैलरी वालों के लिए लोन पूरा होते समय उम्र इक्कीस से साठ साल, और अपना काम करने वालों के लिए इक्कीस से पैंसठ साल होनी चाहिए।"
CIBIL_650 = "कम से कम छह सौ पचास या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।"

FACTS = {
    "personal": {
        "name": "पर्सनल लोन",
        "age": [AGE_BOTH],
        "who": ["पर्सनल लोन सैलरी वाले, प्रोफ़ेशनल और अपना काम करने वाले ले सकते हैं।"],
        "income": ["सैलरी वालों की महीने की सैलरी कम से कम पंद्रह हज़ार रुपये होनी चाहिए, और ये शहर और कंपनी के हिसाब से बदल सकती है।",
                   "अपना काम करने वालों की कम से कम सालाना इनकम बिज़नेस के हिसाब-किताब के अनुसार देखी जाती है।"],
        "experience": ["सैलरी वालों को अभी की कंपनी में कम से कम एक साल लगातार काम किया होना चाहिए।", "अपना काम करने वालों का बिज़नेस कम से कम दो साल से चल रहा होना चाहिए।"],
        "credit": [CIBIL_650],
        "all": ["age", "income", "experience", "credit"],
    },
    "lap": {
        "name": "प्रॉपर्टी के बदले लोन",
        "age": ["अपना काम करने वालों की उम्र लोन पूरा होते समय इक्कीस से पैंसठ साल होनी चाहिए।"],
        "who": ["प्रॉपर्टी के बदले लोन बिज़नेस करने वाले, दुकानदार, ट्रेडर, मैन्युफ़ैक्चरर और सर्विस देने वाले ले सकते हैं।"],
        "income": ["बिज़नेस का सालाना टर्नओवर लोन की रकम के हिसाब से तय सीमा जितना होना चाहिए।"],
        "experience": ["बिज़नेस कम से कम दो साल से चल रहा होना चाहिए।"],
        "profit": ["पिछले दो साल से बिज़नेस मुनाफ़े में होना चाहिए।"],
        "credit": [CIBIL_650],
        "all": ["who", "age", "experience", "income", "profit", "credit"],
    },
    "construction": {
        "name": "कंस्ट्रक्शन लोन",
        "age": [AGE_BOTH],
        "who": ["कंस्ट्रक्शन लोन सैलरी वाले, अपना काम करने वाले प्रोफ़ेशनल और बिज़नेस के मालिक ले सकते हैं।"],
        "income": ["सैलरी वालों की महीने की सैलरी कम से कम पच्चीस हज़ार रुपये होनी चाहिए, और ये शहर और कंपनी के हिसाब से बदल सकती है।",
                   "अपना काम करने वालों का कम से कम सालाना टर्नओवर बिज़नेस के हिसाब-किताब के अनुसार देखा जाता है।"],
        "property": ["जिस ज़मीन पर निर्माण करना है, वो ज़मीन आवेदन करने वाले की अपनी होनी चाहिए।"],
        "credit": [CIBIL_650],
        "all": ["age", "income", "property", "credit"],
    },
    "vehicle": {
        "name": "पुरानी कमर्शियल गाड़ी का लोन",
        "age": [AGE_BOTH],
        "who": ["ये लोन ट्रांसपोर्ट या लॉजिस्टिक्स कंपनी में काम करने वाले सैलरी वाले, अपना काम करने वाले, गाड़ियों के बेड़े के मालिक और ट्रांसपोर्ट बिज़नेस चलाने वाले ले सकते हैं।"],
        "experience": ["सैलरी वालों को कम से कम एक साल का काम का अनुभव चाहिए।", "अपना काम करने वालों का बिज़नेस कम से कम दो साल से चल रहा होना चाहिए।"],
        "income": ["लोन चुकाने के लिए आपकी इनकम का पक्का और नियमित ज़रिया होना चाहिए।"],
        "credit": ["अच्छी क्रेडिट हिस्ट्री के साथ कम से कम छह सौ पचास का सिबिल स्कोर चाहिए।"],
        "all": ["who", "age", "experience", "income", "credit"],
    },
    "business": {
        "name": "बिज़नेस लोन",
        "who": ["बिज़नेस लोन के लिए आप भारत के नागरिक हों और अपना काम करते हों।"],
        "experience": ["आपका बिज़नेस कम से कम तीन साल पुराना होना चाहिए।"],
        "credit": ["कम से कम सात सौ या उससे ऊपर का सिबिल स्कोर बेहतर माना जाता है।"],
        "all": ["who", "experience", "credit"],
    },
    "term": {
        "name": "टर्म लोन",
        "who": ["टर्म लोन आम ग्राहकों के लिए नहीं है, ये योग्य एनबीएफसी, वित्तीय संस्थाओं और दूसरी रेगुलेटेड लेंडिंग संस्थाओं के लिए है।"],
        "approval": ["पात्रता हमारी अंदरूनी क्रेडिट जाँच, कंपनी की पॉलिसी, सरकारी नियमों और लागू शर्तें पूरी होने पर निर्भर करती है।"],
        "partner": ["हमारा तरीका मज़बूत क्रेडिट जाँच, ज़िम्मेदार लेंडिंग, पारदर्शी प्रक्रिया, समय पर काम और लंबे संस्थागत रिश्तों पर आधारित है।"],
        "all": ["who", "approval"],
    },
}

_PRODUCTS = (
    ("term", r"\bterm\s+(?:loan|lone)\b|टर्म\s+लोन"),
    ("construction", r"\bconstruction\b|\bnirman\b|\b(?:ghar|makaan|makan)\s+(?:bana\w*|banwa\w*)|\b(?:build|construct)\w*\s+(?:a\s+|my\s+)?(?:house|home)"),
    ("lap", r"\bloan\s+against\s+(?:my\s+)?property\b|\blap\b|\bmortgage\s+loan\b|\bproperty\s+(?:loan|lone)\b|\bproperty\s+(?:par|pe|per|ke\s+(?:badle|upar|against))\b"
            r"|\b(?:makaan|makan|ghar|dukaan|dukan|zameen|jameen)\s+(?:par|pe|per|girvi\s+rakh\w*\s+ke|ke\s+(?:badle|upar))\s+(?:\w+\s+)?(?:loan|lone)\b"),
    ("vehicle", r"\bcommercial\s+(?:vehicle|gaadi|gadi)\b|\bused\s+(?:commercial\s+)?(?:vehicle|truck|bus)\b|\b(?:vehicle|gaadi|gadi|truck|bus|tempo|pick\s*up)\s+(?:ka\s+|ke\s+liye\s+|ke\s+upar\s+|par\s+|pe\s+)?(?:loan|lone)\b"
                r"|\b(?:loan|lone)\s+(?:for|on)\s+(?:a\s+|my\s+)?(?:used\s+)?(?:truck|bus|commercial|vehicle)\b|\bpurani\s+(?:gaadi|gadi|truck|bus)\b"),
    ("business", r"\b(?:business|bijness|bizness|vyapar|vyapaar)\s+(?:loan|lone)\b|बिज़नेस\s+लोन"),
    ("personal", r"\b(?:personal|parsanal|persnal)\s+(?:loan|lone)\b|पर्सनल\s+लोन"),
)
_ASPECTS = (
    ("partner", r"\bpartner\b|\b(?:kyun|why)\b.{0,30}\b(?:judein|jude|tie\s*up|laxmi|lakshmi)\b"),
    ("profit", r"\b(?:profit\w*|munafa|munafe|muaafa|loss|nuksaa?n|ghaata|ghata)\b"),
    ("property", r"\b(?:zameen|jameen|zamin|plot|land)\b.{0,45}\b(?:apni|meri|mere\s+naam|naam|zaroori|jaruri|honi|chahiye|own)\b|\b(?:apni|own)\b.{0,20}\b(?:zameen|jameen|plot|land)\b|\bownership\b"),
    ("credit", r"\b(?:cibil|sibil|civil\s+score|credit\s+score|score|credit\s+history)\b"),
    ("experience", r"\b(?:experience|anubhav|tajurba|vintage|continuity|stability)\b|\b(?:kitne|kitna)\s+(?:saal|time|samay|mahine)\b.{0,40}\b(?:job|naukri|nokri|business|kaam|purana|chal\w*|company)\b"
                   r"|\b(?:job|naukri|nokri|business|kaam)\b.{0,30}\b(?:kitne|kitna)\s+(?:saal|time|purana)\b|\bhow\s+(?:many\s+years|long|old)\b.{0,30}\b(?:job|business|work\w*)\b"),
    ("age", r"\b(?:age|umar|umra|umr)\b|\bhow\s+old\b|\bkitne\s+saal\s+(?:ka|ki|ke)\s+(?:aadmi|log|vyakti|hona|honi)\b"),
    ("income", r"\b(?:income|salary|sailri|kamai|kamaai|tankh\w*|aamdani|turn\s*over|earning\w*)\b"),
    ("who", r"\bkaun\s*(?:kaun\s*)?(?:le|apply|lai)\b|\bkaun\s+(?:\w+\s+){0,2}(?:le\s+sakt\w*|apply)\b|\bkis\s*ko\s+(?:\w+\s+){0,3}mil\w*\b|\bkisko\b|\bkiske\s+liye\b|\bwho\s+can\b|\bwho\s+is\s+eligible\b|\bemployment\s+type\b|\b(?:nri|citizen)\b"
            r"|\bkya\s+(?:main|mai|hum)\b.{0,30}\ble\s+sakt\w*"),
    ("all", r"\b(?:eligib\w*|criteria|patrata|paatrata|yogyata|qualify|shart\w*|requirement\w*)\b|\b(?:loan|lone)\s+(?:lene\s+)?ke\s+liye\s+kya\s*-?\s*(?:kya\s+)?(?:chahiye|chaiye|hona|lagta|lagega)\b"
            r"|\bkya\s+(?:kya\s+)?(?:chahiye|hona\s+chahiye)\b.{0,25}\b(?:loan|lone)\b|\bke\s+(?:liye|lie)\b.{0,45}\bkya\b.{0,14}\b(?:chahiye|chaiye|hona|lagta|lagega)\b|\bto\s+kya\s+(?:kya\s+)?(?:chahiye|chaiye)\b|\bwhat\b.{0,20}\b(?:needed|required)\b.{0,20}\bloan\b"),
)
_ASKS = r"\?|\b(?:kyun|kyu|kyon|kya|kaise|kab|kitn\w*|kaun|kis\w*|batao|bataiye|bata\s+d\w+|bataye|milega|milegi|sakta|sakti|sakte|chahiye\s+hota|what|how|who|why|which|can|is|are|do|does|tell)\b"
_NOT_THIS = r"\b(?:document\w*|kagaz|kaagaz|emi|kist|interest|byaaj|byaj|fee|fees|charge\w*|branch\w*|address|owner|malik|number|time\s+lagega|kitne\s+din|kab\s+milega)\b"
_OWN_STATEMENT = r"^\W*(?:ji\s+|haan\s+)?(?:meri|mera|mere|main|mai|i|my)\b(?!.*(?:\?|\bkya\b|\bkitn|\bmilega\b|\ble\s+sakt|\bcan\b))"


def product_of(text: str) -> str:
    low = text.lower()
    return next((name for name, pattern in _PRODUCTS if re.search(pattern, low)), "")


def answer(text: str, loan_type=None):
    """The lines that answer an eligibility question, or None. `loan_type` is what the customer said they want, used when the question names no loan."""
    low = text.lower()
    if not re.search(_ASKS, low) or re.search(_NOT_THIS, low) or re.search(_OWN_STATEMENT, low):
        return None
    if re.search(r"\b(?:company|compani|laxmi|lakshmi)\b.{0,25}\b(?:kitne|kitna)\s+(?:saal|sal)\s+(?:se|puran[ai])\b", low) and not re.search(r"\b(?:job|naukri|nokri|kaam|experience|meri|mera|business|chahiye)\b", low):
        return None                                      # how old OUR company is: the saved company answer
    named = product_of(text)
    aspects = [name for name, pattern in _ASPECTS if re.search(pattern, low)]
    if "partner" in aspects:                              # "partner kyun karein?" is the term-loan page: for lending institutions
        named, aspects = "term", ["partner"]
    if named == "term" and not aspects:
        aspects = ["all"]
    if not aspects:
        return None
    product = named or {"business": "business", "vehicle": "vehicle", "personal": "personal", "construction": "construction", "property": "lap", None: "personal", "": "personal"}.get(loan_type, "")
    if not product:
        return None                                      # payday, salary, home, gold: no published rules, handled as before
    if not named and product == "personal" and aspects[0] in ("age", "credit", "income", "all"):
        return None                                      # the saved personal-loan answers already cover these, as before
    facts = FACTS[product]
    asked = aspects[0]
    if asked == "credit":
        return None                                      # every CIBIL question is answered by cibil.py, with the loan's name and figure
    if asked == "all":
        keys = facts["all"]
    elif asked in facts:
        keys = [asked]
    else:
        return None
    lines = [line for key in keys for line in facts[key]]
    if asked == "all":
        lines.insert(0, f"जी, {facts['name']} की मुख्य शर्तें ये हैं।")
    if asked in ("all", "credit") and product != "term":
        lines.append(TEAM)
    return lines


def all_lines() -> list:
    out = [TEAM]
    for facts in FACTS.values():
        out.append(f"जी, {facts['name']} की मुख्य शर्तें ये हैं।")
        out += [line for key, lines in facts.items() if key not in ("name", "all") for line in lines]
    return list(dict.fromkeys(out))
