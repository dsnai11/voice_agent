"""Ria's replies in the caller's language.

Every reply Ria writes is Hindi. localize() turns it into English / Gujarati / Marwari one sentence at a time:
  1. i18n/<lang>.json   Hindi sentence -> sentence in that language (checked by people, see train/i18n_check.py)
  2. templates          names, amounts, phone numbers, times, today's date
  3. nothing found      the Hindi sentence is kept (callers of all three languages follow simple Hindi) and noted in calls/untranslated.jsonl
Marwari is written in Devanagari (Rajasthani village forms: म्हारो, कांई, चाइजे, कितरो, सा ...), Gujarati in Gujarati script, English in Roman letters.
"""
import datetime
import json
import os
import re
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
_TABLES = {}
_MISSING_LOG = os.path.join(HERE, "calls", "untranslated.jsonl")
SPLIT = re.compile(r"(?<=[।?!])\s+")


def table(lang: str) -> dict:
    if lang not in _TABLES:
        path = os.path.join(HERE, "i18n", f"{lang}.json")
        try:
            with open(path, encoding="utf-8") as f:
                _TABLES[lang] = json.load(f)
        except (OSError, ValueError):
            _TABLES[lang] = {}
        try:                                                              # lines that name a person: their translations stay on this PC too
            with open(os.path.join(HERE, "knowledge", "local_facts.json"), encoding="utf-8") as f:
                for entry in json.load(f).values():
                    if isinstance(entry, dict) and entry.get("hi") and entry.get(lang):
                        for hi, other in zip(SPLIT.split(entry["hi"]), [entry[lang]]):
                            _TABLES[lang][hi] = other
        except (OSError, ValueError, AttributeError):
            pass
    return _TABLES[lang]


def reload():
    _TABLES.clear()


# ---------------------------------------------------------------- templates
TIME_WORDS = {
    "en": {"आधे घंटे बाद": "in half an hour", "एक घंटे बाद": "in an hour", "दो घंटे बाद": "in two hours", "अभी": "right now", "आज": "today", "कल": "tomorrow", "परसों": "the day after tomorrow",
           "सुबह": "in the morning", "दोपहर": "in the afternoon", "शाम": "in the evening", "रात": "at night", "बजे": "o'clock"},
    "gu": {"आधे घंटे बाद": "અડધા કલાક પછી", "एक घंटे बाद": "એક કલાક પછી", "दो घंटे बाद": "બે કલાક પછી", "अभी": "હમણાં", "आज": "આજે", "कल": "કાલે", "परसों": "પરમ દિવસે",
           "सुबह": "સવારે", "दोपहर": "બપોરે", "शाम": "સાંજે", "रात": "રાત્રે", "बजे": "વાગ્યે"},
    "mwr": {"आधे घंटे बाद": "आधा घंटा पछै", "एक घंटे बाद": "एक घंटा पछै", "दो घंटे बाद": "दो घंटा पछै", "अभी": "अबार", "आज": "आज", "कल": "काल", "परसों": "परसूं",
            "सुबह": "सवेरे", "दोपहर": "दोपहर में", "शाम": "सांझ", "रात": "रात", "बजे": "बजे"},
}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
          "gu": ["જાન્યુઆરી", "ફેબ્રુઆરી", "માર્ચ", "એપ્રિલ", "મે", "જૂન", "જુલાઈ", "ઑગસ્ટ", "સપ્ટેમ્બર", "ઑક્ટોબર", "નવેમ્બર", "ડિસેમ્બર"],
          "mwr": ["जनवरी", "फरवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]}
DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "gu": ["સોમવાર", "મંગળવાર", "બુધવાર", "ગુરુવાર", "શુક્રવાર", "શનિવાર", "રવિવાર"],
        "mwr": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "इतवार"]}
HI_NUM = {"एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12}


_ENDINGS = {"के बाद": {"en": "or later", "gu": "પછી", "mwr": "रै बाद"}, "कभी भी": {"en": "at any time", "gu": "ગમે ત્યારે", "mwr": "कदैई भी"}}


def _when(phrase: str, lang: str) -> str:
    tail = [words[lang] for k, words in _ENDINGS.items() if k in phrase]
    if tail:
        for k in _ENDINGS:
            phrase = phrase.replace(k, " ")
        return " ".join([_when(phrase, lang)] + tail).strip()
    t = TIME_WORDS[lang]
    out = []
    rest = phrase
    for k in ("आधे घंटे बाद", "एक घंटे बाद", "दो घंटे बाद"):
        if k in rest:
            out.append(t[k])
            rest = rest.replace(k, " ")
    words = rest.split()
    i = 0
    clock = None
    while i < len(words):
        w = words[i]
        if i + 1 < len(words) and words[i + 1] == "बजे":
            n = words[i]
            clock = n if n.isdigit() else str(HI_NUM.get(n, n))
            i += 2
            continue
        if w in t:
            out.append(t[w])
        i += 1
    if clock:
        out.append(f"at {clock} o'clock" if lang == "en" else f"{clock} {t['बजे']}")
    if lang == "en":
        out.sort(key=lambda x: 0 if x in ("today", "tomorrow", "the day after tomorrow", "right now") else 1)
        return " ".join(out)
    return " ".join(out)


def _templates(s: str, lang: str, name: str):
    """Sentences that carry a name, an amount, a number or a time."""
    branch = _branch_sentence(s, lang)
    if branch:
        return branch
    m = re.fullmatch(r"धन्यवाद (.+) जी।", s)
    if m:
        return {"en": f"Thank you, {name or m.group(1)}.", "gu": f"આભાર {gu_script(m.group(1))} જી.", "mwr": f"धन्यवाद {m.group(1)} सा।"}[lang]
    m = re.fullmatch(r"जी, (\d+) रुपये, नोट कर लिया।", s)
    if m:
        n = m.group(1)
        return {"en": f"Noted, {n} rupees.", "gu": f"જી, {n} રૂપિયા, નોંધી લીધા.", "mwr": f"जी, {n} रुपया, नोट कर लिया।"}[lang]
    m = re.fullmatch(r"जी, (\d+) रुपये। क्या यह सही है\?", s)
    if m:
        n = m.group(1)
        return {"en": f"{n} rupees. Is that correct?", "gu": f"જી, {n} રૂપિયા. શું આ બરાબર છે?", "mwr": f"जी, {n} रुपया। कांई ओ सही है?"}[lang]
    m = re.fullmatch(r"जी, (\d+) रुपये।", s)
    if m:
        n = m.group(1)
        return {"en": f"{n} rupees.", "gu": f"જી, {n} રૂપિયા.", "mwr": f"जी, {n} रुपया।"}[lang]
    m = re.fullmatch(r"आपका नंबर (\d+) है, क्या यह सही है\?", s)
    if m:
        n = m.group(1)
        return {"en": f"Your number is {n}. Is that correct?", "gu": f"તમારો નંબર {n} છે, શું આ બરાબર છે?", "mwr": f"आपरो नंबर {n} है, कांई ओ सही है?"}[lang]
    m = re.fullmatch(r"मैं दोबारा पढ़ती हूँ, आपका नंबर (\d+) है, क्या यह सही है\?", s)
    if m:
        n = m.group(1)
        return {"en": f"Let me read it again: your number is {n}. Is that correct?", "gu": f"હું ફરીથી વાંચું છું, તમારો નંબર {n} છે, શું આ બરાબર છે?",
                "mwr": f"म्हैं फेर पढ़ूं हूं, आपरो नंबर {n} है, कांई ओ सही है?"}[lang]
    m = re.fullmatch(r"अभी तक (\d+) अंक मिले हैं, बाकी के अंक भी बता दीजिए।", s)
    if m:
        n = m.group(1)
        return {"en": f"I have got {n} digits so far, please say the remaining digits too.", "gu": f"અત્યાર સુધી {n} અંક મળ્યા છે, બાકીના અંક પણ જણાવો.",
                "mwr": f"अबार तांई {n} अंक मिल्या है, बाकी रा अंक भी बताओ सा।"}[lang]
    m = re.fullmatch(r"ठीक है जी, टीम आपको (.+) कॉल करेगी।", s)
    if m:
        w = _when(m.group(1), lang)
        return {"en": f"Okay, our team will call you {w}.", "gu": f"ઠીક છે જી, ટીમ તમને {w} કૉલ કરશે.", "mwr": f"ठीक है सा, टीम आपनै {w} कॉल करसी।"}[lang]
    m = re.fullmatch(r"ठीक है (.+) जी, आपकी सारी जानकारी नोट हो गई है।", s)
    if m:
        return {"en": f"Alright {name or m.group(1)}, all your details are noted.", "gu": f"ઠીક છે {gu_script(m.group(1))} જી, તમારી બધી માહિતી નોંધાઈ ગઈ છે.",
                "mwr": f"ठीक है {m.group(1)} सा, आपरी सगळी जाणकारी नोट हो गई है।"}[lang]
    m = re.fullmatch(r"(.+) जी, (क्या हमारी टीम आपको इसी नंबर पर कॉल कर सकती है\?|हमारी टीम आपको कॉल करके आगे की जानकारी दे दे, चलेगा\?)", s)
    if m:
        rest = table(lang).get(m.group(2))
        if rest:
            return {"en": f"{name or m.group(1)}, {rest}", "gu": f"{gu_script(m.group(1))} જી, {rest}", "mwr": f"{m.group(1)} सा, {rest}"}[lang]
    m = re.fullmatch(r"जी, आज (.+) है।", s)
    if m:
        n = datetime.date.today()
        d = f"{DAYS[lang][n.weekday()]}, {n.day} {MONTHS[lang][n.month - 1]} {n.year}"
        return {"en": f"Today is {d}.", "gu": f"આજે {d} છે.", "mwr": f"आज {d} है।"}[lang]
    return None


_LOAN_NAMES = {"पर्सनल लोन": {"en": "personal loan", "gu": "પર્સનલ લોન", "mwr": "पर्सनल लोन"},
               "प्रॉपर्टी के बदले लोन": {"en": "loan against property", "gu": "પ્રોપર્ટી સામેની લોન", "mwr": "प्रॉपर्टी रै बदळै लोन"},
               "कंस्ट्रक्शन लोन": {"en": "construction loan", "gu": "કન્સ્ટ્રક્શન લોન", "mwr": "कंस्ट्रक्शन लोन"},
               "पुरानी कमर्शियल गाड़ी का लोन": {"en": "used commercial vehicle loan", "gu": "જૂના કોમર્શિયલ વાહનની લોન", "mwr": "जूनी कमर्शियल गाड़ी रो लोन"},
               "बिज़नेस लोन": {"en": "business loan", "gu": "બિઝનેસ લોન", "mwr": "बिज़नेस लोन"}}


def _loan(name: str, lang: str) -> str:
    return _LOAN_NAMES.get(name, {}).get(lang, name)


def _branch_sentence(s: str, lang: str):
    """The branch answers (branches.py). Place names and addresses are kept as written."""
    states = {"राजस्थान": ("Rajasthan", "રાજસ્થાન"), "मध्य प्रदेश": ("Madhya Pradesh", "મધ્ય પ્રદેશ"), "गुजरात": ("Gujarat", "ગુજરાત"),
              "उत्तर प्रदेश": ("Uttar Pradesh", "ઉત્તર પ્રદેશ"), "छत्तीसगढ़": ("Chhattisgarh", "છત્તીસગઢ"), "महाराष्ट्र": ("Maharashtra", "મહારાષ્ટ્ર")}

    def st(h):
        return h if lang == "mwr" else states.get(h, (h, h))[0 if lang == "en" else 1]

    def digits(h):
        if lang == "mwr":
            return h
        words = {"शून्य": ("zero", "શૂન્ય"), "एक": ("one", "એક"), "दो": ("two", "બે"), "तीन": ("three", "ત્રણ"), "चार": ("four", "ચાર"), "पाँच": ("five", "પાંચ"),
                 "छह": ("six", "છ"), "सात": ("seven", "સાત"), "आठ": ("eight", "આઠ"), "नौ": ("nine", "નવ")}
        return " ".join(words.get(w, (w, w))[0 if lang == "en" else 1] for w in h.split())

    rules = [
        (r"ठीक है जी, लोन की रकम बदलकर (\d+) रुपये कर दी है।", lambda m: {"en": f"Okay, I have changed the loan amount to {m[1]} rupees.", "gu": f"ઠીક છે જી, લોનની રકમ બદલીને {m[1]} રૂપિયા કરી દીધી છે.",
            "mwr": f"ठीक है सा, लोन री रकम बदळ'र {m[1]} रुपया कर दी है।"}),
        (r"ठीक है जी, महीने की इनकम बदलकर (\d+) रुपये कर दी है।", lambda m: {"en": f"Okay, I have changed the monthly income to {m[1]} rupees.", "gu": f"ઠીક છે જી, મહિનાની આવક બદલીને {m[1]} રૂપિયા કરી દીધી છે.",
            "mwr": f"ठीक है सा, महीना री कमाई बदळ'र {m[1]} रुपया कर दी है।"}),
        (r"ठीक है जी, आपका नाम बदलकर (.+) कर दिया है।", lambda m: {"en": f"Okay, I have changed your name to {_roman(m[1])}.", "gu": f"ઠીક છે જી, તમારું નામ બદલીને {gu_script(m[1])} કરી દીધું છે.",
            "mwr": f"ठीक है सा, आपरो नाम बदळ'र {m[1]} कर दियो है।"}),
        (r"ठीक है जी, आपका शहर बदलकर (.+) कर दिया है।", lambda m: {"en": f"Okay, I have changed your city to {m[1]}.", "gu": f"ઠીક છે જી, તમારું શહેર બદલીને {m[1]} કરી દીધું છે.",
            "mwr": f"ठीक है सा, आपरो शहर बदळ'र {m[1]} कर दियो है।"}),
        (r"जी, (\d+) लोन मिलाकर (\d+) रुपये नोट कर लिए।", lambda m: {"en": f"I have noted {m[1]} loans, {m[2]} rupees in total.", "gu": f"{m[1]} લોન મળીને {m[2]} રૂપિયા નોંધી લીધા.",
            "mwr": f"जी, {m[1]} लोन मिला'र {m[2]} रुपया नोट कर लिया।"}),
        (r"जी, आपका नाम (.+) नोट है।", lambda m: {"en": f"Your name is noted as {_roman(m[1])}.", "gu": f"તમારું નામ {gu_script(m[1])} નોંધાયેલું છે.", "mwr": f"जी, आपरो नाम {m[1]} नोट है।"}),
        (r"जी, आपने (\d+) रुपये का लोन बताया था, वो नोट है।", lambda m: {"en": f"You asked for a loan of {m[1]} rupees, and it is noted.", "gu": f"તમે {m[1]} રૂપિયાની લોન કહી હતી, તે નોંધાયેલી છે.",
            "mwr": f"जी, आप {m[1]} रुपया रो लोन बतायो हो, वो नोट है।"}),
        (r"जी, आपका नंबर (\d+) नोट है।", lambda m: {"en": f"Your number is noted as {m[1]}.", "gu": f"તમારો નંબર {m[1]} નોંધાયેલો છે.", "mwr": f"जी, आपरो नंबर {m[1]} नोट है।"}),
        (r"जी, लोन की रकम (\d+) रुपये ही नोट है।", lambda m: {"en": f"Yes, the loan amount is noted as {m[1]} rupees.", "gu": f"જી, લોનની રકમ {m[1]} રૂપિયા જ નોંધાયેલી છે.",
            "mwr": f"जी, लोन री रकम {m[1]} रुपया ईज नोट है।"}),
        (r"जी, आपका सिबिल स्कोर (\d+) है।", lambda m: {"en": f"Your CIBIL score is {m[1]}.", "gu": f"જી, તમારો સિબિલ સ્કોર {m[1]} છે.", "mwr": f"जी, आपरो सिबिल स्कोर {m[1]} है।"}),
        (r"जी, आपका सिबिल स्कोर (\d+) नोट कर लिया है।", lambda m: {"en": f"I have noted your CIBIL score of {m[1]}.", "gu": f"જી, તમારો સિબિલ સ્કોર {m[1]} નોંધી લીધો છે.", "mwr": f"जी, आपरो सिबिल स्कोर {m[1]} नोट कर लियो है।"}),
        (r"(.+) के लिए (\d+) या उससे ऊपर का स्कोर बेहतर माना जाता है, इसलिए स्कोर की ये शर्त आप पूरी करते हैं।", lambda m: {
            "en": f"For a {_loan(m[1], 'en')}, a score of {m[2]} or above is preferred, so you meet this score condition.",
            "gu": f"{_loan(m[1], 'gu')} માટે {m[2]} કે તેથી વધુ સ્કોર વધુ સારો ગણાય છે, એટલે સ્કોરની આ શરત તમે પૂરી કરો છો.",
            "mwr": f"{_loan(m[1], 'mwr')} सारू {m[2]} या उणसूं ऊपर रो स्कोर आछो मान्यो जावै है, इण वास्ते स्कोर री आ शरत आप पूरी करो हो।"}),
        (r"(.+) के लिए (\d+) या उससे ऊपर का स्कोर बेहतर माना जाता है, और आपका स्कोर इससे कम है, इसलिए पॉलिसी के हिसाब से अभी आपका स्कोर इस मानक पर नहीं आता।", lambda m: {
            "en": f"For a {_loan(m[1], 'en')}, a score of {m[2]} or above is preferred, and your score is lower, so as per the policy your score does not reach this mark right now.",
            "gu": f"{_loan(m[1], 'gu')} માટે {m[2]} કે તેથી વધુ સ્કોર વધુ સારો ગણાય છે, અને તમારો સ્કોર તેનાથી ઓછો છે, એટલે પોલિસી પ્રમાણે અત્યારે તમારો સ્કોર આ ધોરણ પર આવતો નથી.",
            "mwr": f"{_loan(m[1], 'mwr')} सारू {m[2]} या उणसूं ऊपर रो स्कोर आछो मान्यो जावै है, अर आपरो स्कोर इणसूं कम है, इण वास्ते पॉलिसी रै हिसाब सूं अबार आपरो स्कोर इण मानक माथै कोनी आवै।"}),
        (r"(.+) के लिए कम से कम (\d+) का स्कोर चाहिए, इसलिए स्कोर की ये शर्त आप पूरी करते हैं।", lambda m: {
            "en": f"A {_loan(m[1], 'en')} needs a score of at least {m[2]}, so you meet this score condition.",
            "gu": f"{_loan(m[1], 'gu')} માટે ઓછામાં ઓછો {m[2]} સ્કોર જોઈએ, એટલે સ્કોરની આ શરત તમે પૂરી કરો છો.",
            "mwr": f"{_loan(m[1], 'mwr')} सारू कम सूं कम {m[2]} रो स्कोर चाइजे, इण वास्ते स्कोर री आ शरत आप पूरी करो हो।"}),
        (r"(.+) के लिए कम से कम (\d+) का स्कोर चाहिए, इसलिए अभी आप पॉलिसी की ये शर्त पूरी नहीं करते।", lambda m: {
            "en": f"A {_loan(m[1], 'en')} needs a score of at least {m[2]}, so you do not meet this policy condition right now.",
            "gu": f"{_loan(m[1], 'gu')} માટે ઓછામાં ઓછો {m[2]} સ્કોર જોઈએ, એટલે અત્યારે તમે પોલિસીની આ શરત પૂરી કરતા નથી.",
            "mwr": f"{_loan(m[1], 'mwr')} सारू कम सूं कम {m[2]} रो स्कोर चाइजे, इण वास्ते अबार आप पॉलिसी री आ शरत पूरी कोनी करो।"}),
        (r"(.+) ब्रांच का पिनकोड है (.+)।", lambda m: {"en": f"The pincode of the {m[1]} branch is {digits(m[2])}.", "gu": f"{m[1]} બ્રાંચનો પિનકોડ છે {digits(m[2])}.",
            "mwr": f"{m[1]} ब्रांच रो पिनकोड है {m[2]}।"}),
        (r"ठीक है जी, आपका बिज़नेस (.+) में है, नोट कर लिया।", lambda m: {"en": f"Okay, your business is in {m[1]}, I have noted it.", "gu": f"ઠીક છે જી, તમારો બિઝનેસ {m[1]}માં છે, નોંધી લીધું.",
            "mwr": f"ठीक है सा, आपरो बिज़नेस {m[1]} में है, नोट कर लियो।"}),
        (r"जी हाँ, (.+) में हमारी ब्रांच है, ज़िला (.+), (.+)।", lambda m: {"en": f"Yes, we have a branch in {m[1]}, district {m[2]}, {st(m[3])}.",
            "gu": f"જી હા, {m[1]}માં અમારી બ્રાંચ છે, જિલ્લો {m[2]}, {st(m[3])}.", "mwr": f"जी हां सा, {m[1]} में म्हारी ब्रांच है, जिलो {m[2]}, {st(m[3])}।"}),
        (r"पता है, (.+)।", lambda m: {"en": f"The address is {m[1]}.", "gu": f"સરનામું છે, {m[1]}.", "mwr": f"पतो है, {m[1]}।"}),
        (r"पिनकोड है (.+)।", lambda m: {"en": f"The pincode is {digits(m[1])}.", "gu": f"પિનકોડ છે {digits(m[1])}.", "mwr": f"पिनकोड है {m[1]}।"}),
        (r"जी हाँ, (.+) में हमारी (\d+) ब्रांच हैं: (.+)।", lambda m: {"en": f"Yes, we have {m[2]} branches in {m[1]}: {m[3].replace('और दूसरी जगहें', 'and other places')}.",
            "gu": f"જી હા, {m[1]}માં અમારી {m[2]} બ્રાંચ છે: {m[3].replace('और दूसरी जगहें', 'અને બીજી જગ્યાઓ')}.",
            "mwr": f"जी हां सा, {m[1]} में म्हारी {m[2]} ब्रांच है: {m[3].replace('और दूसरी जगहें', 'अर दूजी जगां')}।"}),
        (r"जी हाँ, (.+) में हमारी (\d+) ब्रांच हैं।", lambda m: {"en": f"Yes, we have {m[2]} branches in {st(m[1])}.",
            "gu": f"જી હા, {st(m[1])}માં અમારી {m[2]} બ્રાંચ છે.", "mwr": f"जी हां सा, {m[1]} में म्हारी {m[2]} ब्रांच है।"}),
        (r"आप किस जगह की ब्रांच का पता चाहेंगे\?", lambda m: {"en": "Which branch's address would you like?", "gu": "તમને કઈ જગ્યાની બ્રાંચનું સરનામું જોઈએ છે?",
            "mwr": "आपनै कुणसी जगां री ब्रांच रो पतो चाइजे?"}),
        (r"आप किस शहर या गाँव में रहते हैं\?", lambda m: {"en": "Which town or village do you live in?", "gu": "તમે કયા શહેર કે ગામમાં રહો છો?",
            "mwr": "आप कुणसै शहर या गांव में रैवो हो?"}),
        (r"जी, आप किस शहर या गाँव की ब्रांच के बारे में पूछ रहे हैं\?", lambda m: {"en": "Which town or village branch are you asking about?",
            "gu": "તમે કયા શહેર કે ગામની બ્રાંચ વિશે પૂછો છો?", "mwr": "जी, आप कुणसै शहर या गांव री ब्रांच रै बारै में पूछ रह्या हो?"}),
        (r"माफ़ कीजिए, हमारी ब्रांच लिस्ट में अभी (.+) की ब्रांच नहीं दिख रही है।", lambda m: {"en": f"Sorry, I do not see a branch in {m[1]} in our branch list yet.",
            "gu": f"માફ કરજો, અમારી બ્રાંચની યાદીમાં હાલ {m[1]}ની બ્રાંચ દેખાતી નથી.", "mwr": f"माफ करज्यो सा, म्हारी ब्रांच लिस्ट में अबार {m[1]} री ब्रांच कोनी दीसै।"}),
        (r"टीम आपको सबसे पास की ब्रांच बता देगी।", lambda m: {"en": "Our team will tell you the nearest branch.", "gu": "ટીમ તમને સૌથી નજીકની બ્રાંચ જણાવશે.",
            "mwr": "टीम आपनै सगळां सूं नेड़ी ब्रांच बता देसी।"}),
    ]
    for pattern, make in rules:
        m = re.fullmatch(pattern, s)
        if m:
            return make(m)[lang]
    return None


def gu_script(text: str) -> str:
    """Devanagari -> Gujarati script (the two Unicode blocks have the same layout, 0x180 apart): used for names inside Gujarati sentences."""
    return "".join(chr(ord(c) + 0x180) if "ँ" <= c <= "ॣ" else c for c in text)


def _log_missing(s: str, lang: str):
    try:
        os.makedirs(os.path.dirname(_MISSING_LOG), exist_ok=True)
        with open(_MISSING_LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps({"lang": lang, "text": s}, ensure_ascii=False) + "\n")
    except OSError:
        pass


def _roman(name: str) -> str:
    """The new name in English letters: the caller's own spelling from the form, set just before the reply is translated."""
    return getattr(_CALLER, "name", "") or name


_CALLER = threading.local()            # each reply is translated in one thread from start to end: its name stays its own (two calls at once never mix)


def sentence(s: str, lang: str, name: str = "") -> str:
    key = s.strip()
    if not key or lang == "hi":
        return s
    tr = table(lang).get(key)
    if tr:
        return tr
    tpl = _templates(key, lang, name)
    if tpl:
        return tpl
    if re.search(r"[ऀ-ॿ]", key):
        _log_missing(key, lang)
    return s


def localize(text: str, lang: str, name: str = "") -> str:
    """The whole reply, sentence by sentence."""
    _CALLER.name = name
    if not text or lang == "hi" or lang not in ("en", "gu", "mwr"):
        return text
    return " ".join(sentence(p, lang, name) for p in SPLIT.split(text.strip()) if p.strip())


def sentences_missing(lang: str, hindi_sentences) -> list:
    """Hindi sentences that have no translation yet (used by train/i18n_check.py)."""
    t = table(lang)
    return [s for s in hindi_sentences if s not in t and _templates(s, lang, "") is None]
