"""The customer leads: when they ask something, Ria answers THAT and does not push her next form question (owner's request, 2026-11-28).

After an answer she only invites more questions. The form continues when the customer says they have nothing more to ask
("theek hai", "nahi", "aage boliye") or simply gives the detail she still needs. Nothing here states a rate, an EMI figure
or a loan limit: those are not approved.
"""
import re

INVITE_LINE = "और कुछ जानना हो तो पूछिए।"
RESUME_LINE = "जी बिल्कुल।"
RANGE_LINE = "हर लोन में कम से कम और ज़्यादा से ज़्यादा कितनी रकम मिलेगी, ये आपकी एलिजिबिलिटी पर निर्भर करता है, सही रकम टीम बताएगी।"
EMI_LINE = "जी, ईएमआई रकम, इंटरेस्ट और टाइम पर निर्भर करती है, इसलिए अभी सही नंबर नहीं बता सकती। टीम पूरा हिसाब बता देगी।"
SAY_AGAIN_LINE = "माफ़ कीजिए, मैं आपका सवाल ठीक से समझ नहीं पाई। एक बार फिर बताइए।"
BUSINESS_LINE = "ठीक है जी, आपका बिज़नेस {place} में है, नोट कर लिया।"

_EMI = r"\b(?:emi'?s?|e\s*m\s*i|kist|kisht|installment|instalment)\b|ईएमआई|किस्त"
_HOW_MUCH = r"\b(?:ban(?:egi|ega|engi|ti|ta|egee)|kitni|kitna|kitne|aayegi|aaegi|ayegi|aaega|calculate|calculation|hisaab|hisab|how\s+much)\b|बनेगी|कितनी|कितना"
_NOT_AMOUNT = r"\b(?:date|tarikh|tareekh|taarikh|kab|bounce|bounced|late|miss|badal\w*|change|chal\s+rah\w*|chal\s+rhi|kat\s+(?:gayi|gai|gaya)|pending|jama|receipt|raseed)\b|तारीख"

_LOANS = r"\bloans?\b|\blone\b|लोन"
_EVERY = (r"\b(?:sab|sabhi|saare|sare|saari|sari|tamam|all)\b|\bkaun\s*kaun\b|\bkon\s*kon\b|\bjis\s+(?:jis\s+)?(?:type|tarah|prakar)|\b(?:kis|kitne|kitni)\s+(?:type|types|tarah|prakar)\b"
          r"|\bkais[ei]\s+(?:kais[ei]\s+)?loans?\b|\btype\s+ke\s+(?:bhi\s+)?loans?\b|\bwhat\s+(?:kind|type)s?\b|\bsab\s*kuch\b|कौन\s*कौन|सभी|सारे")
_TELL = r"\b(?:bata\w*|bta\w*|dijiye|deti|dete|deta|milte|milta|jaan\w*|jankari|samjha\w*|provide|offer|what|which|tell|explain)\b|बता|देती|देते"
_ONE_KIND = r"\b(?:personal|payday|pay\s*day|salary|gold|home|business|vehicle|car|bike|property|construction)\s+(?:loan|lone)\b"
_RANGE = r"\bminimum\b|\bmaximum\b|\b(?:kam|zyada|jyada|adhik)\s+se\s+(?:kam|zyada|jyada|adhik)\b|\bsab\s*kuch\b|न्यूनतम|अधिकतम"

_NOTHING_MORE = (r"\W*(?:(?:ji|haan|han|ha|nahi|nahin|nai|nhi|no|bas|ok|okay|theek|thik|hai|he|accha|acha|achha|samajh|gaya|gayi|aaya|aayi|aur|kuch|kuchh|nothing|more|ab|abhi|"
                 r"aage|badho|badhiye|badhein|badhte|chaliye|chalo|boliye|bolo|puchiye|poochiye|pooch|puch|lijiye|lo|itna|itni|hi|enough|thats|that|all|thank|thanks|you|dhanyavaad|dhanyawad|shukriya|fine|alright|yes|"
                 r"हाँ|हां|नहीं|बस|ठीक|है|जी|अच्छा|और|कुछ|आगे|बोलिए|धन्यवाद)(?:\W+|$))+")

_WANTS_TELLING = r"\b(?:bata(?:o|iye|ye|do|iyega|ao)?|bata\s+(?:do|dijiye|dun|den?)|btao|bataiye|samjhao|samjhaiye|jaanna|janna|jankari|jaankari|tell\s+me)\b|बताइए|बताओ|बता\s+दीजिए"
_FIRST_TELL_ME = r"\b(?:pehle|pahle|pehele|phle|first)\b.{0,60}\b(?:bata|bta|samjha|tell)"


def _has(pattern: str, text: str) -> bool:
    return re.search(pattern, text.lower()) is not None


def asks_emi_amount(text: str) -> bool:
    """"meri EMI kya banegi?" asks for the amount, not for the due date."""
    return _has(_EMI, text) and _has(_HOW_MUCH, text) and not _has(_NOT_AMOUNT, text)


def asks_all_loans(text: str) -> bool:
    """"aap jis type ke bhi loan dete ho, sab bata do"."""
    return _has(_LOANS, text) and _has(_EVERY, text) and _has(_TELL, text) and not _has(_ONE_KIND, text) and not _has(_EMI, text)


def asks_range(text: str) -> bool:
    return _has(_RANGE, text)


def nothing_more(text: str) -> bool:
    """After "ask me if you want to know more": the customer has nothing to ask, so the form goes on."""
    low = text.lower().strip()
    return len(low.split()) <= 8 and re.fullmatch(_NOTHING_MORE, low) is not None


def wants_telling(text: str) -> bool:
    """"... bata dijiye": the customer wants to hear something; this is not an answer to a form question."""
    return _has(_WANTS_TELLING, text)


def first_tell_me(text: str) -> bool:
    """"nahi, pehle aap mujhe ye bataiye": the "nahi" is not an answer to her question."""
    return _has(_FIRST_TELL_ME, text)


def business_place(text: str) -> str:
    """"main Jaipur se hoon par mera business Bhilwara mein hai" -> "Bhilwara" (only places in the branch list)."""
    import branches

    low = text.lower()
    if not re.search(r"\b(?:business|bijness|bizness|dukaan|dukan|shop|factory|vyapar|dhandha)\b", low) or re.search(r"\b(?:branch\w*|office|address|pincode|pin\s*code|kahan|kaha)\b", low):
        return ""
    place = places_said(low)[0]
    if place:
        return place
    after = re.split(r"\b(?:business|bijness|bizness|dukaan|dukan|shop|factory|vyapar|dhandha)\b", low)[-1]
    return branches.find_state(after) if re.search(r"\b(?:mein|me|main|in)\b", after) else ""


def asks_loan_on_a_thing(text: str) -> bool:
    """"bhains par loan milta hai?", "zameen ke liye loan dete ho?": a question whether a loan is given on / for something."""
    return bool(re.search(r"\b(?:par|pe|upar|ke\s+liye)\s+(?:bhi\s+)?(?:loan|lone)\s+(?:\w+\s+)?(?:milta|milti|milega|milegi|mil\s+sakt\w*|dete|deti|doge|hota|hoga)\b", text.lower()))


def wants_loan_talk(text: str) -> bool:
    """"loan ke baare mein discussion karna hai", "loan ki baat karte hain": they want to talk about taking a loan.
    A sentence about a loan they already have, or a "no", does not count."""
    low = text.lower()
    if re.search(r"\b(?:nahi|nahin|nai|no|not|don'?t|chal\s+rah\w*|chalu|purana|puran[ei]|pehle\s+se|already|band|close|foreclos\w*|emi|kist|kisht|mera\s+loan|meri\s+loan)\b", low):
        return False
    talk = r"(?:discus+\w*|baa?t\s*(?:\w+\s+)?(?:kar\w*)|jaa?n\s*kaa?ri|jaa?nna|poo?ch+\w*|pu?ch+\w*)"
    return bool(re.search(r"\b(?:loan|lone)\s+(?:ke|ki)\s+(?:(?:baare|bare|baarey)\s+(?:mein|me|main|m)|regarding|related|silsile\s+mein|vishay\s+mein)\s+(?:(?:mujhe|aapse|aap\s+se|aap|thod[ai]|kuch|kuchh|aur|detail\s+mein|bhi|ek\s+baar|hi)\s+){0,4}" + talk, low)
                or re.search(r"\b(?:loan|lone)\s+(?:ki\s+baa?t|(?:ke\s+)?(?:regarding|related))\s+(?:(?:thod[ai]|bhi|hi)\s+)?kar\w*", low)
                or re.search(r"\b(?:discuss|talk|speak|know)\w*\s+(?:to\s+you\s+)?(?:about|regarding|on)\s+(?:a\s+|the\s+|some\s+)?loan", low))


# question -> the approved answer that belongs to it (None = nothing approved: she says the team will confirm)
_TOPICS = (
    ("", r"\bshare\b.{0,25}\b(?:bhaa?v|price|daam|keemat|kimat)\b"),                    # nothing approved about the share price
    ("company_facts_unknown", r"\b(?:md|m\.d|ceo|cfo|managing\s+director|director|chairman)\b.{0,30}\b(?:naam|name|kaun|kon)\b|\b(?:naam|name|kaun|kon)\b.{0,20}\b(?:md|ceo|managing\s+director|director|chairman)\b"),
    ("website", r"\bweb\s*-?\s*site\b"),
    ("company_deposit", r"\b(?:fd|f\.d\.|fixed\s+deposit|deposit)\b.{0,25}\b(?:karwa\w*|karva\w*|karte|karti|lete|leti|le\s+sakt\w*|jama|rakh\w*|hoti|milti|karaate|karate)\b|\b(?:aap|company)\b.{0,25}\b(?:fd|fixed\s+deposit|deposit)\b"),
    ("company_career", r"\b(?:company|aapke\s+yahan|aapke\s+yaha)\b.{0,25}\b(?:naukri|job|vacancy|hiring)\b|\b(?:naukri|vacancy)\b.{0,20}\b(?:company|aapke\s+yahan)\b"),
    ("company_customers", r"\bkitne\b.{0,15}\b(?:customer\w*|grahak|clients?)\b"),
    ("office_info", r"\b(?:sunday|itvaar|itwar|ravivaar|saturday|shanivaar)\b.{0,25}\b(?:office|branch|khul\w*|band|chhutti)\b|\b(?:office|branch)\b.{0,20}\b(?:sunday|itvaar|itwar|ravivaar)\b"),
    ("company_doing", r"\bcompany\b.{0,20}\b(?:kab\s+(?:bani|bni|shuru|banai|banayi|khuli|start)|kis\s+saal)\b|\b(?:share\s*market|stock\s*exchange|listed)\b"),
    ("rbi_registered", r"\bcompany\b.{0,20}\b(?:fraud|farji|farzi|fake|nakli)\b|\b(?:fraud|farzi|farji|fake)\b.{0,20}\bcompany\b"),
    ("products_offered", r"\bsirf\s+(?:loan|lone)\b.{0,20}\b(?:dete|karte|deti|karti)\b|\baur\s+kya\s+(?:kaam\s+)?(?:karte|karti)\b.{0,15}\bcompany\b"),
    ("emi_bounce_effect", r"\b(?:emi|e\s*m\s*i|kist|kisht)\b.{0,30}\b(?:late|bounce\w*|miss\w*|chook\w*|na\s+bhar\w*|nahi\s+bhar\w*)\b|\b(?:late|bounce|miss)\b.{0,20}\b(?:emi|kist)\b"),
    ("age_limit", r"\b(?:meri|mera|my)\s+(?:age|umar|umr)\b.{0,60}\b(?:loan|milega|milegi|chalega)\b|\bage\s+limit\b|\b(?:umar|umr|age)\s+kitni\s+(?:honi|chahiye)"),
    ("office_info", r"\b(?:branch|office|ofis|shakha)\b.{0,25}\b(?:kab\s+(?:khul\w*|band)|khul(?:ti|ta|te)|timing\w*|kitne\s+baje|time\s+kya)\b|\b(?:timing\w*|kitne\s+baje)\b.{0,25}\b(?:branch|office)\b"),
    ("payment_how", r"\b(?:emi|kist|kisht)\b.{0,25}\b(?:kaise|kahan|kaha|kidhar)\b.{0,15}\b(?:bhar\w*|jama|pay|de(?:ni|na|te|nge)?)\b|\b(?:emi|kist)\b.{0,15}\bpayment\s+kaise\b"),
    ("language", r"\b(?:hindi\s+ke\s+(?:alawa|alava|siva)|kaun\s*s[ie]\s+(?:bhasha|language)|(?:bhasha|language)\w*\s+(?:aati|bol\s+sakt))"),
    ("company_doing", r"\bcompany\b.{0,20}\b(?:kab\s+se|kitni\s+purani|kitne\s+saal)\b"),
    ("how_apply", r"\b(?:online\s+)?apply\b.{0,20}\bkaise\b|\bkaise\b.{0,20}\bapply\b"),
    (None, r"\b(?:kisan|kisaan|farmer|mahila|women|woman|ladies|student)\w*\b.{0,30}\b(?:loan|scheme|yojana)\b|\b(?:loan|scheme|yojana)\b.{0,20}\b(?:kisan|kisaan|farmer|mahila|women|ladies|student)\w*\b"),
)


# the saved questions are in Hindi-like Roman letters, so a question asked in English is matched here (None = nothing approved)
_ENGLISH = (
    (None, r"\b(?:farmers?|women|woman|ladies|students?)\b"),
    ("otp_safety", r"\b(?:otp|password|cvv)\b|\bmy pin\b"),
    ("data_safety", r"\b(?:data|details|information|documents)\b.{0,20}\b(?:safe|secure|private|protected)\b|\bprivacy\b"),
    ("payment_how", r"\bhow\s+(?:do|can|should|will)\s+i\s+(?:pay|repay)\b|\bpay\s+(?:my|the)\s+(?:emi|instal\w*)\b"),
    ("emi_bounce_effect", r"\bemi\b.{0,25}\b(?:late|bounce\w*|miss\w*)\b|\b(?:late|miss\w*)\b.{0,15}\bemi\b"),
    ("what_is_emi", r"\bwhat\s+(?:is|does)\s+(?:an?\s+)?emi\b(?!\s+(?:on|for|of))|\bmeaning\s+of\s+emi\b"),
    ("emi_amount", r"\bmy\s+emi\b|\bhow\s+much\b.{0,20}\bemi\b|\bemi\b.{0,20}\b(?:will|would)\s+(?:be|i)\b|\bcalculate\b.{0,15}\bemi\b"),
    ("prepayment", r"\b(?:close|foreclose|prepay|pay\s+off|repay)\w*\b.{0,30}\b(?:early|before|earlier|in\s+advance)\b|\bforeclos\w*\b|\bpre-?payment\b"),
    ("processing_fee", r"\bprocessing\s+(?:fee|charge)s?\b|\b(?:what|any)\b.{0,20}\b(?:fees?|charges)\b|\bfees?\s+(?:and\s+charges|for\s+the\s+loan)\b"),
    ("interest_rate", r"\binterest\s+rate\b|\brate\s+of\s+interest\b|\bhow\s+much\s+interest\b"),
    ("tenure", r"\btenure\b|\brepayment\s+period\b|\bhow\s+(?:long|many\s+months|many\s+years)\b.{0,30}\b(?:repay|pay\s+back|pay\s+it)\b|\bloan\s+(?:duration|period)\b"),
    ("disbursal_time", r"\bhow\s+(?:much\s+time|long|soon|many\s+days)\b.{0,40}\b(?:get|receive|disburs\w*|approv\w*|take)\b|\bwhen\s+will\s+i\s+get\b"),
    ("will_i_get_loan", r"\bguarantee[d]?\b(?!\s+or)|\bwill\s+i\s+(?:definitely\s+)?get\s+(?:the|a|this)\s+loan\b|\bwill\s+my\s+loan\s+be\s+(?:approved|sanctioned)\b|\bis\s+(?:it|my\s+loan)\s+(?:sure|confirmed)\b"),
    ("guarantor", r"\bguarantor\b|\bcollateral\b|\bmortgage\b.{0,20}\b(?:need|require)\w*"),
    ("low_cibil", r"\b(?:low|bad|poor)\s+(?:cibil|credit)\b|\b(?:cibil|credit)\s+score\b.{0,20}\b(?:low|bad|poor)\b"),
    ("age_limit", r"\bage\s+limit\b|\bmy\s+age\b|\bhow\s+old\s+(?:do|should|must)\s+i\b"),
    ("eligibility", r"\beligib\w*\b|\bminimum\s+(?:salary|income)\b|\bwho\s+can\s+apply\b"),
    ("how_much_loan", r"\bhow\s+much\s+(?:loan|amount|money)\b.{0,25}\b(?:can|will)\s+i\s+get\b|\bmaximum\s+(?:loan|amount)\b"),
    ("products_offered", r"\b(?:which|what)\s+(?:kinds?\s+of\s+|types?\s+of\s+)?loans\b|\b(?:other|more)\s+loans\b|\bdo\s+you\s+(?:give|offer|provide)\s+(?:a\s+)?(?:home|business|vehicle|car|gold)\s+loans?\b"),
    ("company_doing", r"\bhow\s+old\s+is\s+(?:your|the)\s+company\b|\bsince\s+when\b|\bhow\s+long\s+has\s+(?:your|the)\s+company\b"),
    ("number_source", r"\b(?:where|how)\s+did\s+you\s+get\s+my\s+number\b"),
    ("office_info", r"\b(?:office|branch)\s+(?:timings?|hours)\b|\bopening\s+hours\b|\bwhat\s+time\b.{0,20}\b(?:office|branch)\b"),
    ("documents", r"\b(?:what|which)\s+(?:all\s+)?documents?\b"),
    ("how_apply", r"\bhow\s+(?:do|can|should)\s+i\s+apply\b"),
)
_ENGLISH_ASK = r"\b(?:what|how|which|when|where|why|can|could|do|does|is|are|will|would|am|may|tell\s+me)\b"
_HINDI_WORDS = r"\b(?:hai|hain|kya|kaise|kitna|kitni|kab|mujhe|mera|meri|aap|nahi|chahiye|batao|bataiye|ka|ki|ke)\b"


def english_topic(text: str):
    low = text.lower()
    if not re.search(_ENGLISH_ASK, low) or re.search(_HINDI_WORDS, low):
        return False, None
    for key, pattern in _ENGLISH:
        if re.search(pattern, low):
            return True, key
    return False, None


MD_NAME = r"(?:md|ceo|cfo|director|chairman) ka (?:naam|name) (?:batao|bataiye|bata do|bata dijiye)"


def topic_of(text: str):
    """(True, answer id or None) for a question of one of the kinds above, else (False, None). Only for questions."""
    low = text.lower()
    hit, key = english_topic(text)
    if hit:
        return hit, key
    if re.search(MD_NAME, low):
        return True, "company_facts_unknown"
    if not re.search(r"\?|\b(?:kya|kaise|kab|kitn\w*|kaun|kahan|kaha|milega|milegi|milta|milti|hai\s+kya|hoga|chalega)\b|\b(?:karte|karti|karate|karaate|karwate|karwaate|karvate|karvaate|lete|leti)\s+(?:ho|hain|hai)\b", low):
        return False, None
    if re.search(r"\b(?:cibil|sibil|civil|score)\b", low):        # a CIBIL question that also mentions a late EMI stays a CIBIL question
        return False, None
    for key, pattern in _TOPICS:
        if re.search(pattern, low):
            return True, key
    return False, None


# words that can make up "no, I have nothing more to ask"; one other word ("sawal hai ki EMI...", "samajh nahi aaya") and it is not that
_END_WORDS = set("""nahi nahin nai nhi no na nope kuch kuchh koi aur bhi ab abhi mujhe mereko hume humein hame mera meri ko toh to ji sir madam haan han ha bas itna itni itana hi he hai hain tha thi the ho hoon hun
puchha pucha poocha poochha puchna poochna puchhna poochhna puchni poochni puchta puchti puchte poochta poochti poochte puchhta puchhti puchu poochu puchun poochun puchhu pucho poocho puchh pooch puchon puchana poochana pochna pochha pocha puchnaa poochnaa puchu puchunga puchungi poochunga poochungi puchenge poochenge pooch puch puchhunga sawal sawaal saval swal question doubt baat
karni karna karunga karungi chahiye chahie chaiye theek thik sahi ok okay accha achha acha thank thanks you dhanyavaad dhanyawad dhanyabad dhanyavad dhanyvad dhanyawaad dhanyvaad shukriya namaste bye alvida chalo chaliye rakhta rakhti
rakhte rakho rakh raha rahi rahe rha rhi gaya gayi gya done finished enough nothing more else that thats all im i am fine good great phone call cut band kar karo kariye kijiye do dijiye
ruko rehne sa naa na kai kain kayi kaain koni nathi biju bija doosra dusra puchvu puchvanu poochvu poochvanu puchhvu puchhno puchhnu poochhno pucchno joiti joitu zarur zaroor jaroorat anything ask want to any question questions have dont don't do not i've ive ruko rehne zaroorat zarurat jarurat madad help information jankari samajh gaya aa aapke liye kaafi kaaphi kafi kaphi""".split())
_SAYS_NO_OR_BYE = r"\b(?:nahi|nahin|nai|nhi|no|nope|nothing|bas|bye|alvida|dhany[aw]?[a-z]*d|shukriya|thanks|thank|done|enough|finished|rakhta|rakhti|rakhte|namaste)\b|\bho\s+gaya\b|\bthat'?s\s+all\b"


def says_finished(text: str) -> bool:
    """The customer has nothing more: "nahi puchha", "nahi bas itna hi tha", "kuch nahi puchna", "no thanks", "bas ho gaya, bye"."""
    low = re.sub(r"[^a-z' ]", " ", text.lower()).replace("'", "")
    words = low.split()
    if not words or len(words) > 12 or not re.search(_SAYS_NO_OR_BYE, low):
        return False
    if re.search(r"\b(?:samajh|sunai|suna|sun)\b.{0,20}\b(?:nahi|nahin|nai)\b|\b(?:nahi|nahin|nai)\b.{0,12}\b(?:samajh|sunai|suna)", low):        # "samajh nahi aaya"
        return False
    if re.search(r"\bnahi\s*,|\bno\s*,", text.lower()) and re.search(r"\b(?:puchna|poochna|sawa?al|question)\s+(?:hai|he)\b", low):          # "nahi, ek sawal hai"
        return False
    if re.search(r"\b(?:ek|do|aur\s+ek|ek\s+aur|doosra|dusra|biju|bija|another|one\s+more|i\s+have\s+a)\s+(?:sawa?al|question|baat)\b(?!\s+(?:bhi\s+)?nahi)", low):
        return False
    asking = {"kya"} if any(w.startswith(("puch", "pooch", "pucch")) for w in words) else set()          # Marwari "aur kain koni puchhno" arrives as "aur kya nahi ..."
    return all(w in _END_WORDS or w in asking for w in words)


# ------------------------------------------------------------------ the company, its owner, and talking to a person
CONTACT_LINES = ["जी, यहाँ से मैं कॉल ट्रांसफ़र नहीं कर सकती, पर आप हमारी टीम से सीधे बात कर सकते हैं।",
                 "हमारा टोल-फ्री नंबर एक आठ शून्य शून्य, एक दो एक, सात सात चार सात है, और ईमेल आईडी है एनक्वायरी ऐट एल आई एफ सी डॉट इन।",
                 "आप इन पर बात कर लीजिए, आपकी जो भी दिक्कत हो, टीम आपकी मदद करेगी।"]
CONTACT_LINE = " ".join(CONTACT_LINES)
WEBSITE_LINE = "जी, हमारी वेबसाइट है एल आई एफ सी डॉट को डॉट इन।"

_PERSON = r"(?:human|humen|yuman|hyuman|ewman|umr|insaa?n|aadmi|admi|vyakti|bande|banda|person|executive|agent|officer|manager|team|staff|karamchari|employee|logo?n?|kisi|kisee|koi|owner|malik|sir|madam)"
_WANTS_PERSON = (rf"\b{_PERSON}\b(?:\s+\w+){{0,2}}?\s+se\s+(?:\w+\s+){{0,3}}?(?:baat|bat)\b(?!\s+kar\s*ke)"
                 rf"|\b(?:unse|unsey|inse)\s+(?:\w+\s+){{0,2}}?(?:baat|bat)\s+(?:karni|karna|karwa\w*|karva\w*|karao|karaiye)"
                 r"|\bcall\b[^.?]{0,15}\b(?:connect|transfer|forward)\b|\b(?:connect|transfer)\b[^.?]{0,15}\bcall\b|\b(?:connect)\s+(?:kar\w*|kara\w*)"
                 r"|\b(?:talk|speak|connect\s+me)\s+(?:to|with)\s+(?:a\s+|an\s+|some\s+|your\s+|the\s+)?(?:real\s+)?(?:human|person|someone|somebody|agent|representative|executive|manager|team|staff|officer)\b"
                 r"|\b(?:team|office|company)\s+(?:ka|ke)\s+(?:mobile\s+|phone\s+)?number\b")


def wants_person(text: str) -> bool:
    """"mujhe kisi insaan se baat karni hai", "call connect karao", "can I talk to a person?" """
    low = text.lower()
    if re.search(r"\b(?:nahi|nahin)\s+(?:karni|karna|chahiye)\b|\bbaat\s+nahi\s+karni\b|\bkar\s*ke\s+(?:bata|batat)", low):
        return False
    return _has(_WANTS_PERSON, low)


_OWNER = (r"\b(?:honor|onor)\b[^.?]{0,20}\bka\s+(?:naam|name)\b|\b(?:company|compani|kampani|laxmi\s+india|lakshmi\s+india)\b[^.?]{0,25}\b(?:maanik|manik|maalick|honor|onor)\b|\b(?:company|compani|kampani|laxmi\s+india|lakshmi\s+india|lifc|iska|uska|iske|aapke\s+yahan)\b[^.?]{0,30}\b(?:owner|ownar|onar|oner|maalik|malik|founder|promoter|sansthapak)\b"
          r"|\b(?:owner|ownar|onar|maalik|malik|founder|promoter)\b[^.?]{0,25}\b(?:kaun|kon|ka\s+naam|company|name)\b"
          r"|\b(?:kaun|kon)\b[^.?]{0,25}\b(?:owner|maalik|malik|founder|promoter)\b"
          r"|\b(?:company|compani|kampani|ye|yeh)\b[^.?]{0,25}\b(?:kisne|kis\s+ne|kinne)\b[^.?]{0,20}\b(?:bana\w*|shuru|khol\w*|start)\b|\b(?:kisne|kis\s+ne|kinne)\b[^.?]{0,25}\b(?:bana\w*|shuru|khol\w*|start)\b[^.?]{0,25}\bcompany\b"
          r"|\bcompany\s+(?:kiski|kis\s+ki)\b|\bkiski\s+(?:hai\s+)?(?:ye\s+|yeh\s+)?company\b"
          r"|\bwho\s+(?:is\s+the\s+)?(?:owns?|owner|founded|founder|started|made|runs)\b[^.?]{0,25}\b(?:company|laxmi|firm|organi\w+)\b|\b(?:owner|founder)\s+of\s+(?:the|your|this)\s+company\b|\bwho\s+owns\b[^.?]{0,15}\bcompany\b")
_ABOUT = (r"\b(?:company|compani|kampani)\s+(?:vaise\s+|yeh\s+|ye\s+)?kya\s+hai\b|\b(?:company|compani|kampani)\b[^.?]{0,30}\b(?:kis\s+(?:cheez|chiz|chij|kaam)|kya\s+(?:karti|kaam|karte)|kaisi\s+(?:company|hai)|kis\s+type|kis\s+tarah)"
          r"|\b(?:kis\s+(?:cheez|chiz|chij))\s+(?:ki|ka)\s+(?:hai\s+)?company\b|\bwhat\s+(?:does|is)\s+(?:your|the|this)\s+company\b(?:\s+do)?|\bwhat\s+kind\s+of\s+company\b|\bwhat\s+do\s+you(?:r\s+company)?\s+do\b")
_OWN_THING = r"\b(?:main|mai|mein|hum|i\s+am|i'm|mera|meri|my)\b[^.?]{0,25}\b(?:owner|malik|maalik)\b|\b(?:ghar|dukaan|dukan|gaadi|gadi|property|zameen|jameen|shop|house|vehicle)\s+(?:ka|ke|ki)\s+(?:owner|malik|maalik)\b"


def company_questions(text: str) -> list:
    """Which of "about" / "owner" the sentence asks (both can be asked at once)."""
    low = text.lower()
    out = []
    if _has(_ABOUT, low):
        out.append("about")
    if _has(_OWNER, low) and not _has(_OWN_THING, low):
        out.append("owner")
    return out


def local_fact(key: str, lang: str = "hi") -> str:
    """A fact that is kept only on this PC; "" when the file is not there (then she says the team will confirm)."""
    import json
    import os

    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge", "local_facts.json"), encoding="utf-8") as f:
            return json.load(f).get(key, {}).get(lang, "")
    except (OSError, ValueError, AttributeError):
        return ""


# ------------------------------------------------------------------ "bas, ab phone rakh do": the call ends, at any step
_PUT_DOWN = r"(?:rakh\s*(?:do|dijiye|dijie|dena|deta|deti|dete|raha|rahi|rahe|rha|rhi|lo|lijiye|diya\s+jaye)|rakhiye|rakho|rakhta|rakhti|rakhte|rakhu\w*|rakhoon\w*|kaat\w*|kat\s*(?:do|karo|kar|dijiye|dena|deta|deti|raha|rahi)|cut\w*|band\s+(?:karo|kar\s*(?:do|dijiye|dena|dete|deta|deti|raha|rahi)|kariye|kijiye)|disconnect\w*|muko|mooko|melo|mel\s*do)"
_END_CALL = (
    # "ab aap phone rakh do", "call kaat dijiye", "main phone rakhta hoon"
    rf"\b(?:phone|fon|fone|call|kol|line)\b(?:\s+(?:ko|ab|aap|ko\s+ab|please|to|toh))*\s+{_PUT_DOWN}\b",
    rf"\b{_PUT_DOWN}\s+(?:ab\s+)?(?:aap\s+)?(?:phone|fon|call)\b",
    # the listener writes "phone rakh" as "phone tak" / "phone rak"
    r"\bab\s+(?:aap\s+)?(?:phone|fon|call)\s+(?:tak|rak|rakh)\b",
    # "bas itni hi baat karni thi"
    r"\b(?:bas|sirf)\s+(?:itni|itnee|itna|itti|yahi|yehi)\s+(?:hi\s+|si\s+)?(?:baat|bat)\b|\b(?:itni|itnee|itti)\s+hi\s+(?:baat|bat)\s+(?:karni|karna|karnee|thi|hai|he)\b",
    # "mujhe aage / aur baat nahi karni"
    r"\b(?:aur|aage|ab|jyada|zyada)\s+(?:\w+\s+){0,2}?(?:baat|bat)\s+(?:nahi|nahin|nai)\s+(?:karni|karna|karunga|karungi|karnee)\b",
    # "jo jankari chahiye thi woh mil gayi"
    r"\b(?:jo|jitni|jitna)\b.{0,25}\b(?:jaa?n?kaa?ri|information|jaanna|janna|poochna|puchna)\b.{0,35}\b(?:mil\s*(?:gayi|gai|gaya|gyi|chuki|chuka)|le\s+(?:li|liya)|ho\s+(?:gayi|gai|gaya)|de\s+(?:di|diya))\b",
    # English
    r"\b(?:hang\s+up|end\s+(?:the|this)\s+call|disconnect\s+(?:the\s+)?call|that'?s\s+all\s+i\s+(?:needed|wanted)|i\s+am\s+done|i'?m\s+done)\b",
)
# "that is all, finished": only when the whole sentence is made of such words (so "bas do lakh" or "do saal ho gaya" is never this)
_DONE_ONLY = r"(?:(?:bas|ji|haan|han|ha|nahi|nahin|nai|no|ok|okay|theek|thik|hai|he|accha|acha|achha|chalo|chaliye|bhai|sir|madam|ab|mera|meri|mere|kaam|baat|itna|itni|hi|tha|thi|thank|thanks|you|dhanyavad|dhanyavaad|dhanyawad|shukriya)\s+)*"
_DONE_PHRASE = r"(?:bas\s+(?:ho\s+(?:gaya|gya|gayi|gai)|itna\s+hi|itni\s+hi|itna\s+kaafi|kaafi\s+hai|rehne\s+do)|ho\s+(?:gaya|gya)\s+bas|kaam\s+ho\s+(?:gaya|gya)|baat\s+(?:khatam|khatm|ho\s+gayi|ho\s+gai|poori\s+ho\s+gayi))"
_KEEP_ON = (r"\b(?:mat|na\s+(?:rakh|kaat)|nahi\s+(?:rakh\w*|kaat\w*|katna|rakhna|band)|ruko|rukiye|ruk\s+jao|hold|ek\s+(?:minute|min|second)|abhi\s+nahi|kyun|kyu|kyon|dobara|phir\s+se|fir\s+se)\b"
            r"|\b(?:band|cut|kat|kaat)\w*\s+(?:ho\s+)?(?:gaya|gayi|gai|tha|thi|jata|jati|raha\s+hai|rahi\s+hai)\b|\b(?:phone|call)\s+(?:band|cut)\s+(?:tha|thi|hai\s+mera)\b|\?")


def keeps_call(text: str) -> bool:
    """"phone mat kaatna", "ek minute ruko", "call cut ho gayi thi", a question: whatever else it says, this is no goodbye."""
    return _has(_KEEP_ON, re.sub(r"\s+", " ", text.lower()).strip())


def wants_to_end(text: str, asked=None, mid_number: bool = False) -> bool:
    """The customer is finishing the call. Nothing doubtful counts: a plain "theek hai", "nahi" or "bas do lakh" never does."""
    low = re.sub(r"\s+", " ", text.lower()).strip()
    if _has(_KEEP_ON, low):
        return False
    if _has(r"^(?:nahi|nahin|no)\b.{0,40}\bitna\s+(?:hi\s+)?(?:kaafi|kaaphi|kafi)(?:\s+hai)?\W*$", low):       # "nahi nahi bas, itna kaafi hai"
        return True
    if any(_has(p, low) for p in _END_CALL):
        return not _has(r"\b(?:loan|emi|account|khata|card)\b\s+(?:band|cut)", low)
    if mid_number or asked in ("amount_confirm", "phone_confirm") or re.search(r"\d|\b(?:lakh|laakh|hazaar|hazar|crore|saal|mahine|rupaye|rupye)\b", low):
        return False                                       # "bas ho gaya" while giving the number means the number is complete
    words = " ".join(re.findall(r"[a-z]+", low.replace("'", ""))) + " "
    return re.fullmatch(rf"{_DONE_ONLY}{_DONE_PHRASE}\s+{_DONE_ONLY}", words) is not None


# at "is any loan running?" the answer is about the running loan, even when the listener writes "chahiye" for "chal raha hai"
def answers_running_loan(text: str, asked) -> bool:
    low = text.lower()
    first = r"\b(?:pehla|pahla|phla|first|1st)\s+(?:hi\s+)?(?:loan|lone|time|baar)\b|\b(?:cibil|sibil|civil|score)\b"
    if _has(first, low) and not _has(r"\b(?:interest(?:ed)?\s+nahi|not\s+interested|call\s+mat|phone\s+mat)\b", low):
        return True                                   # "yeh mera first loan hai, koi CIBIL nahi": they want this loan
    if asked not in ("existing_loans", "existing_loan_amount", "existing_emi"):
        return False
    return _has(r"\b(?:koi|aur|doosra|dusra|abhi\s+to|abhi\s+toh)\b", low) and not _has(r"\b(?:interest(?:ed)?\s+nahi|not\s+interested|call\s+mat|phone\s+mat|mujhe\s+(?:yeh\s+|ye\s+)?loan\s+nahi\s+chahiye)\b", low)


# ------------------------------------------------------------------ visiting the office, the head office, applying, two cities
TIMING_LINE = "जी, ऑफ़िस सोमवार से शनिवार, सुबह साढ़े नौ से शाम साढ़े छह तक खुला रहता है, और रविवार को बंद रहता है।"
SUNDAY_LINE = "जी नहीं, रविवार को ऑफ़िस बंद रहता है।"
OPEN_DAYS_LINE = "बाकी दिन, सोमवार से शनिवार, सुबह साढ़े नौ से शाम साढ़े छह तक खुला रहता है।"
VISIT_LINE = "आप इसी समय में आ सकते हैं, और आने से पहले टोल-फ्री नंबर एक आठ शून्य शून्य, एक दो एक, सात सात चार सात पर पक्का कर लीजिए।"
TWO_CITIES_LINE = "आप रहते एक शहर में हैं और काम या बिज़नेस दूसरे शहर में है, इससे लोन में कोई दिक्कत होगी या नहीं, ये टीम कन्फ़र्म करके बताएगी।"
HEARD_BUSINESS_LINE = "माफ़ कीजिए, अब मैंने नोट कर लिया कि आप अपना बिज़नेस करते हैं।"

_PLACE_TO_VISIT = r"\b(?:office|ofis|branch\w*|shakha|daftar|visit|vahaan|wahan|vahan)\b"
_WHEN = r"\b(?:time|timing\w*|taim|samay|kab|kitne\s+baje|baje|sunday|saturday|ravivaa?r|itvaa?r|itwar|shanivaa?r|chhutti|holiday)\b|\bkhul\w*\b|\bband\s+(?:hota|rehta|rahta)"


def visit_lines(text: str, asked=None) -> list:
    """"kis time branch jaun?", "Sunday ko khula rehta hai?", "kal office visit kar sakti hoon?" -> the timing (and Sunday) lines."""
    low = text.lower()
    if re.search(r"\b(?:call|phone|emi|loan\s+kab|kab\s+tak\s+(?:loan|paisa)|kitne\s+din)\b", low):
        return []
    sunday = re.search(r"\b(?:sunday|ravivaa?r|itvaa?r|itwar)\b", low) is not None
    asks = re.search(r"\?|\b(?:kya|kab|kis|kitne|batao|bataiye|chahiye|sakt[aei]|jaun|jau|jaaun|timing\w*|what|when|can)\b", low) is not None
    visiting = re.search(r"\bvisit\b.{0,25}\bsakt\w*|\b(?:office|branch)\b.{0,30}\b(?:aa\s+sakt\w*|aaun|aau)\b|\b(?:aa\s+sakt\w*|visit)\b.{0,25}\b(?:office|branch)\b", low) is not None
    timing = re.search(_WHEN, low) is not None and (re.search(_PLACE_TO_VISIT, low) is not None or sunday and re.search(r"\bkhul\w*|\bband\b|\btime", low) is not None)
    if not asks or not (timing or visiting) or (asked == "callback_time" and not re.search(_PLACE_TO_VISIT, low) and not sunday):
        return []
    if sunday:
        return [SUNDAY_LINE, OPEN_DAYS_LINE]
    return [TIMING_LINE, VISIT_LINE]


_HEAD_OFFICE = r"\b(?:head|had|hed|main|corporate)\s*(?:office|ofis)\b|मुख्य\s+(?:ऑफिस|ऑफ़िस|कार्यालय)"


def wants_head_office(text: str) -> bool:
    low = text.lower()
    return _has(_HEAD_OFFICE, low) and _has(r"\b(?:address|adress|pata|batao|bataiye|bata|kahan|kaha|location|chahiye|aur|where|what)\b|\bjaipur\s+(?:mein|me)\s+hai\b", low)


def asks_process(text: str) -> bool:
    low = text.lower()
    return _has(r"\b(?:process|procedure|prakriya|processing\s+kaise)\b", low) and _has(r"\b(?:kya|kaise|batao|bataiye|what|how)\b", low) and not _has(r"\b(?:fee|fees|charge\w*|time|din|kab|top\s*-?\s*up|topup|transfer|foreclos\w*|preclos\w*|close|band|claim|noc|repay\w*|emi|kist|pay\w*|payment|cibil|sibil|score|complaint|shikayat|kyc|document\w*|kagaz\w*|verification|verify|disburs\w*|insurance|gold)\b", low)


def asks_two_cities(text: str) -> bool:
    """"business Bhilwara mein hai aur main Jaipur mein rehti hoon, koi problem to nahi hogi?" """
    low = text.lower()
    return _has(r"\b(?:problem|dikkat|pareshani|issue|chalega)\b", low) and _has(r"\b(?:rehti|rehta|rahti|rahta|rehte|live)\b", low) and _has(r"\b(?:business|dukaan|dukan|shop|kaam|work\w*|job|naukri|nokri)\b", low)


def says_business(text: str) -> bool:
    """"maine bola ki mera business hai": the answer to "job or business?", said as a complaint."""
    low = text.lower()
    return _has(r"\b(?:mera|meri|apna|apni|my)\b.{0,22}\b(?:business|bijness|bizness|dukaan|dukan)\b", low) and not _has(r"\b(?:job|naukri|nokri)\b", low) \
        and _has(r"\b(?:maine|mene|main\s+ne)\s+(?:\w+\s+){0,2}?(?:bola|bataya|kaha|bol\w*)\b|\bsuna\s+nahi\b|\bsuna\s+nahin\b", low)


def says_i_asked(text: str) -> bool:
    low = text.lower().strip(" .!?")
    return len(low.split()) <= 6 and _has(r"^(?:are\s+|arre\s+)?(?:maine|mene|main\s+ne)\s+(?:aapse\s+|aap\s+se\s+|aapko\s+)?(?:kuch\s+)?(?:puchha|pucha|poocha|poochha)(?:\s+(?:tha|hai))?$", low)


def places_said(text: str):
    """(where the business is, where they live) among the places of the branch list; "" when not clear. A place followed by
    "mein nahi" is refused; one tied to "rehti / rehta / se hoon" is where they live."""
    import branches

    words = re.findall(r"[a-z]+", text.lower())
    found, i = [], 0
    while i < len(words):
        for size in (2, 1):
            part = " ".join(words[i:i + size])
            if i + size <= len(words) and len(part) >= 4:
                place = branches.find_place(part)
                if place and (size == 1 or not branches.find_place(words[i]) and not branches.find_place(words[i + 1])):
                    found.append((i, i + size, place[0]))
                    i += size - 1
                    break
        i += 1
    business = home = ""
    anchor = next((k for k, w in enumerate(words) if w in ("business", "bijness", "bizness", "dukaan", "dukan", "shop", "factory", "vyapar", "dhandha")), None)
    free = []
    for start, end, name in found:
        after, before = words[end:end + 3], words[max(0, start - 2):start]
        if re.search(r"\b(?:rehti|rehta|rahti|rahta|rehte|rehne|rahne|rehnewali|rehnewala)\b", " ".join(after + before)) and "business" not in after[:2] or after[:2] == ["se", "hoon"]:
            home = home or name
        elif re.match(r"(?:(?:mein|me|main|m)\s+)?(?:nahi|nahin|nai)\b", " ".join(after)):
            continue                                              # "business Jaipur mein nahi hai"
        else:
            free.append((start, name))
    if anchor is not None and free:
        following = [n for s, n in free if s > anchor]
        business = following[0] if following else free[-1][1]
    return business, home


def about_place(text: str) -> bool:
    """A sentence that only tells where the business is: its word "business" is not the reason for the loan."""
    low = text.lower()
    return business_place(text) != "" and not _has(r"\bke\s+liye\b|\bbadha\w*|\bshuru\b|\bkholn\w*|\bexpand\w*|\bfor\b", low)


def corrects_place(text: str, saved) -> bool:
    """"mera business Jaipur mein nahi hai, Bhilwara mein hai", or the saved business place said again."""
    low = text.lower()
    place = business_place(text)
    if not place or "?" in text or asks_two_cities(text) or _has(r"\b(?:kya|kaise|kab|kitn\w*|chahiye|batao|bataiye)\b", low):
        return False
    return _has(r"\b(?:nahi|nahin|nai|not)\b", low) or (saved == place and _has(r"\b(?:mera|meri|my|maine|bola|bataya)\b", low))


TOWN_LINE = "जी, कौन से शहर या गाँव से हैं आप?"


WANT_OR_RUNNING_LINE = "जी, बस पक्का कर लूँ, आपको नया लोन चाहिए, या आपका कोई लोन पहले से चल रहा है?"


def business_loan_heard(text: str) -> bool:
    """At "which loan?": "business loan" as the listener writes it ("business phone", "business lone"), or just "business"."""
    low = text.lower().strip(" .!?")
    return _has(r"\b(?:business|bijness|bizness|bijnes)\s+(?:phone|fone|fon|lone|lon|loon|lawn|law|lun)\b", low) or _has(r"^(?:mujhe\s+)?(?:business|bijness|bizness)(?:\s+(?:wala|vala|ke\s+liye))?(?:\s+chahiye)?$", low)


def want_or_running(text: str) -> bool:
    """"Mujhe business loan chal rahi hai" to "which loan?": wanted, or already running? ("mera ... chal raha hai" is clearly running)."""
    low = text.lower()
    return _has(r"^\s*(?:mujhe|muje|mje|hame|hamein)\b.{0,30}\b(?:loan|lone)\s+chal\w*\s+(?:raha|rahi|rha|rhi|hai)\b", low) \
        and not _has(r"\b(?:mera|meri|pehle|pahle|already|ek\s+aur|nahi|nahin|emi|kist|lakh|laakh|hazaar|saal|mahin\w*|chahiye|chaahiye|chahie)\b|\d", low)


def not_running_statement(text: str) -> bool:
    """"loan nahi chal raha hai mera abhi koi": it only says that no loan is running; nothing is asked."""
    low = text.lower()
    return _has(r"\b(?:loan|lone|emi|kist)\b.{0,25}\b(?:nahi|nahin|nai)\s+(?:\w+\s+)?chal|\b(?:koi|abhi)\b.{0,20}\b(?:loan|emi)\b.{0,15}\b(?:nahi|nahin|nai)\s+hai\b|\b(?:nahi|nahin)\s+chal\s+rah\w*.{0,20}\b(?:loan|emi)\b", low) \
        and "?" not in text and not _has(r"\b(?:zaroorat|zarurat|jarurat|jaroorat|need|interest\w*|lena|leni)\b", low) and not _has(r"\b(?:kya|kaise|kab|kitn\w*|kyun|kyu|kaun|batao|bataiye|milega|milegi|sakt\w*|problem|dikkat|zaroori)\b", low)


# ------------------------------------------------------------------ questions customers ask in many ways (owner's list, 2026-12-01)
# Each is answered with an approved reply, or - where the company has approved nothing - by saying the team will confirm.
ITR_LINE = "जी, बिना आई टी आर के लोन होगा या नहीं, ये मैं पक्का नहीं बता सकती। टीम आपके कागज़ देखकर बताएगी।"
VISIT_HOME_LINE = "जी, आपको ब्रांच आना होगा या कोई आपके यहाँ से कागज़ ले जाएगा, ये मैं पक्का नहीं बता सकती। टीम आपको बताएगी।"
PATTA_LINE = "जी, पंचायत के पट्टे वाली या बिना रजिस्ट्री की प्रॉपर्टी पर लोन होगा या नहीं, ये टीम आपके कागज़ की जाँच करके ही बता पाएगी।"
ONLY_ID_LINE = "जी नहीं, सिर्फ़ आधार और पैन काफ़ी नहीं हैं।"
LATER_LINES = {
    "next_month": "ठीक है जी, कोई जल्दी नहीं है। मैंने नोट कर लिया है कि आपसे अगले महीने बात करनी है।",
    "next_week": "ठीक है जी, कोई जल्दी नहीं है। मैंने नोट कर लिया है कि आपसे अगले हफ्ते बात करनी है।",
    "later": "ठीक है जी, कोई जल्दी नहीं है। मैंने नोट कर लिया है कि आपसे बाद में बात करनी है।",
    "tomorrow": "ठीक है जी, मैंने नोट कर लिया है कि आपसे कल बात करनी है।",
}

_NOT_NEEDED_NOW = r"\b(?:abhi|filhaal|filhal|is\s+waqt|abhi\s+to)\b.{0,40}\b(?:(?:zaroorat|zarurat|jarurat|jaroorat|need|requirement)\w*\s+(?:\w+\s+)?(?:nahi|nahin|nai)|(?:nahi|nahin|nai)\s+chahiye)\b|\b(?:loan)\b.{0,25}\b(?:zaroorat|zarurat|jarurat|jaroorat)\w*\s+(?:nahi|nahin|nai)\b|\b(?:abhi\s+nahi)\b"
_ASK_LATER = (("next_month", r"\b(?:agl[ae]|agale|next)\s+(?:mahin\w*|month)\b"), ("next_week", r"\b(?:agl[ae]|agale|next)\s+(?:haft\w*|week)\b"),
              ("later", r"\b(?:baad\s+(?:mein|me|m)|kuch\s+(?:din|time|samay)\s+baad|later)\b"))
_TELL_ME = r"\b(?:batana|bata\s+dena|batayiye|bataiyega|call|phone|baat|sampark|contact|dekh(?:enge|unga|ungi)|sochenge)\w*"


def wants_it_later(text: str) -> str:
    """"abhi loan ki zaroorat nahi hai, agle mahine batana" -> "next_month" (or next_week / later); "" otherwise."""
    low = text.lower()
    # "itni hi baat karni thi, aap mujhse kal baat karna"
    if _has(r"\b(?:itni|itna|bas\s+itni|bas\s+itna)\s+(?:hi\s+)?(?:si\s+)?baat\s+kar(?:ni|na)\s+thi\b|\b(?:abhi|aaj)\s+(?:ke\s+liye\s+)?(?:bas|itna\s+hi)\b.{0,30}\bkal\b", low) and not _has(r"\?|\b(?:kya|kaise|kitn\w*|batao)\b", low):
        return "tomorrow" if _has(r"\bkal\b", low) else ""            # without a time it is simply a goodbye
    if not _has(_NOT_NEEDED_NOW, low):
        return ""
    when = next((key for key, pattern in _ASK_LATER if _has(pattern, low)), "")
    return when if when and (_has(_TELL_ME, low) or when != "later") else ""


_ASKING_HERE = r"\?|\b(?:kya|kaise|kab|kitn\w*|kaun|kahan|milega|milegi|mil\s+(?:jayega|jaega|jaayega|sakta|sakti)|hoga|hogi|ho\s+(?:jayega|jaega|jayegi|sakta|sakti)|chalega|chahiye|padega|padegi|padenge|lagega|lagenge|lagta|batao|bataiye|sakt[aei])\b|\bor\s+not\b|\bcan\s+i\b|\bdo\s+i\b|\bis\s+it\b|\bwill\b"
_SCRIPT_TOPICS = (
    ("closure", r"\b(?:fore\s*-?\s*clos\w*|pre\s*-?\s*clos\w*|pre\s*-?\s*pay\w*)\b"),
    ("late_cibil", r"\b(?:cibil|sibil|civil)\b.{0,60}\b(?:late|bounce\w*|default)\b|\b(?:late|bounce\w*|default)\b.{0,60}\b(?:cibil|sibil|civil)\b"),
    ("itr", r"\bi\s*\.?\s*t\s*\.?\s*r\b|income\s*tax\s+return"),
    ("only_id", r"\b(?:sirf|only|bas|keval|kewal|khali)\b.{0,30}\b(?:aadh?a+r|adhar|aadhar|pan)\b"),
    ("patta", r"\b(?:panchayat|gram\s+panchayat)\b|\b(?:patta|patte|pattaa)\b.{0,60}\b(?:loan|property|ghar|makaan|makan|zameen|jameen)\b|\b(?:property|ghar|makaan|makan|zameen|jameen|plot)\b.{0,40}\b(?:registry|registri)\s+(?:nahi|nahin|nai)\b|\bbina\s+registry\b|\bregistr[yi]\s+(?:nahi|nahin|nai)\b.{0,40}\b(?:property|loan|ghar|makaan|makan|zameen|plot)\b"),
    ("visit_home", r"\b(?:ghar|dukaan|dukan|shop)\b.{0,50}\b(?:aa\s*kar|aake|aaker|aayega|aaega|aaoge|aayenge|aa\s+sakt\w*|aaenge|le\s+ja\w*|collect)\b|\b(?:branch|office)\b.{0,30}\b(?:aana|jaana|jana)\b.{0,20}\b(?:padega|padegi|zaroori|jaruri|hoga|padta)\b|\bghar\s+baithe\b|\bdoor\s*step\b"),
    ("cash_salary", r"\b(?:salary|sailry|pagaa?r|tankhw?a\w*|payment)\b.{0,30}\b(?:cash|nagad|naqad|nakad|haath\s+mein)\b|\b(?:cash|nagad|naqad|nakad)\b.{0,20}\b(?:salary|sailry|pagaa?r|tankhw?a\w*|wala|vala|milti)\b"),
    ("guarantor", r"\b(?:guarantor|gaarantar|garantor|gaarantor|guaranter|zamanat\w*|jamanat\w*)\b|\bgirvi\b|\bgirwi\b|\b(?:property|zameen|jameen|ghar|makaan)\s+ke\s+(?:kagaz|kagaj|kaagaz|papers?)\b.{0,25}\b(?:dene|dena|lagenge|lagega|chahiye|jama|rakhne|rakhna)\b"),
    ("vehicle_share", r"\b(?:gaadi|gadi|vehicle|truck|tractor|bus|tempo|pickup)\b.{0,60}\b(?:percent|pratishat|parsent|%|value\s+ka|keemat\s+ka|kimat\s+ka)"),
    ("rbi", r"\br\s*\.?\s*b\s*\.?\s*i\b.{0,30}\b(?:regist\w*|manyata|approved?|licen[cs]e)\b|\b(?:regist\w*|approved?)\b.{0,30}\br\s*\.?\s*b\s*\.?\s*i\b|\bcompany\b.{0,30}\b(?:registered|register\s+hai|asli|genuine|fraud|farzi)\b"),
    ("hidden", r"\bhidden\b|\b(?:chhupa|chupa|chhipa|chipa)\w*\b.{0,20}\b(?:charge|kharcha|fees?)\b|\b(?:charge|kharcha|fees?)\b.{0,20}\b(?:chhupa|chupa|chhipa|chipa)\w*"),
    ("other_lender", r"\b(?:doosr[iea]|dusr[iea]|other|doosri\s+wali)\s+(?:company|compani|bank|finance)\b.{0,60}\b(?:kam|sast\w*|better|achha|accha)\b|\b(?:aapka|aapki|tumhara)\s+(?:rate|byaaj|byaj|interest)\b.{0,20}\b(?:zyada|jyada|mehenga|mahanga|high)\b"),
)
_APPROVED_FOR = {"closure": "closure_request", "late_cibil": "low_cibil", "cash_salary": "salary_account", "guarantor": "guarantor", "vehicle_share": "vehicle_loan_info", "rbi": "rbi_registered", "hidden": "hidden_charges", "other_lender": "compare_lender"}
_OWN_LINE = {"itr": ITR_LINE, "visit_home": VISIT_HOME_LINE, "patta": PATTA_LINE}
_STATED = ("rbi", "other_lender", "guarantor")        # these may come as a remark, without a question word


def script_topic(text: str):
    """(topic, approved reply id or None, her own line or None) for a question of the list, else None."""
    low = text.lower()
    for topic, pattern in _SCRIPT_TOPICS:
        if _has(pattern, low) and (topic in _STATED or _has(_ASKING_HERE, low)):
            return topic, _APPROVED_FOR.get(topic), _OWN_LINE.get(topic)
    return None


# ------------------------------------------------------------------ every kind of loan (owner's chat of 2026-12-01)
_OUR_LOANS = "हम पर्सनल, बिज़नेस, व्हीकल, कंस्ट्रक्शन और प्रॉपर्टी के बदले लोन देते हैं।"
# kind -> (spoken name, how the form saves it ("" = not offered, not saved), approved reply id or "", her own line, one line said when it is noted)
LOANS = {
    "personal": ("पर्सनल लोन", "personal", "", "जी हाँ, हम पर्सनल लोन देते हैं। इसमें कुछ गिरवी नहीं रखना पड़ता, और इसे ईएमआई में चुकाते हैं।", ""),
    "business": ("बिज़नेस लोन", "business", "business_loan_info", "", "इसमें आमतौर पर कम से कम तीन साल का बिज़नेस देखा जाता है।"),
    "vehicle": ("व्हीकल लोन", "vehicle", "vehicle_loan_info", "", "ये इस्तेमाल की हुई कमर्शियल गाड़ियों, ट्रैक्टर और दोपहिया के लिए है।"),
    "car": ("कार लोन", "vehicle", "", "जी, निजी कार के लोन की पक्की जानकारी टीम देगी। हम इस्तेमाल की हुई कमर्शियल गाड़ियों, ट्रैक्टर और दोपहिया के लिए लोन देते हैं।",
            "निजी कार के लिए मिलेगा या नहीं, ये टीम कन्फ़र्म करेगी।"),
    "construction": ("कंस्ट्रक्शन लोन", "construction", "construction_loan_info", "", "इसके लिए ज़मीन आपकी अपनी होनी चाहिए।"),
    "property": ("प्रॉपर्टी के बदले लोन", "property", "lap_info", "जी हाँ, हम प्रॉपर्टी के बदले लोन देते हैं।", "इसमें आपकी प्रॉपर्टी गिरवी रहती है।"),
    "term": ("टर्म लोन", "", "", "टर्म लोन आम ग्राहकों के लिए नहीं है, ये योग्य एनबीएफसी, वित्तीय संस्थाओं और दूसरी रेगुलेटेड लेंडिंग संस्थाओं के लिए है।", ""),
    "payday": ("पेडे लोन", "payday", "", "जी हाँ, पेडे लोन के लिए मैं आपकी जानकारी ले सकती हूँ। इसकी पूरी शर्तें टीम बताएगी।", "इसकी पूरी शर्तें टीम बताएगी।"),
    "salary": ("सैलरी लोन", "salary", "", "जी हाँ, सैलरी लोन के लिए मैं आपकी जानकारी ले सकती हूँ। इसकी पूरी शर्तें टीम बताएगी।", "इसकी पूरी शर्तें टीम बताएगी।"),
    "home": ("होम लोन", "home", "", "जी, होम लोन हमारी लोन की सूची में अलग से नहीं है, टीम इसे कन्फ़र्म करेगी। घर बनाने के लिए हम कंस्ट्रक्शन लोन, और प्रॉपर्टी के बदले लोन देते हैं।",
             "होम लोन के बारे में टीम कन्फ़र्म करेगी।"),
    "gold": ("गोल्ड लोन", "gold", "", "जी, गोल्ड लोन हमारी लोन की सूची में नहीं है, इसकी जानकारी टीम कन्फ़र्म करेगी।", "गोल्ड लोन के बारे में टीम कन्फ़र्म करेगी।"),
    "education": ("एजुकेशन लोन", "", "", "जी, एजुकेशन लोन हमारी लोन की सूची में नहीं है। " + _OUR_LOANS, ""),
}
_LOAN_TAIL = r"(?:\s+(?:ka|ke\s+liye|ke\s+upar|wala|vala|waala|par|pe|per))?[\s-]*(?:loan|lone|lon\b|finance\b|लोन)"
_LOAN_NAMES = (
    ("term", r"\bterm"),
    ("construction", r"\b(?:construction|constraction|constrution|kanstruction|nirman|(?:ghar|makaa?n)\s+(?:banane|banwane|banvane|banana))"),
    ("property", r"\b(?:property|properti|praparty|proparty|lap|mortgage)"),
    ("business", r"\b(?:business|bijness|bizness|msme|vyapaa?r)"),
    ("car", r"\b(?:car|kaar|four\s*wheeler)"),
    ("vehicle", r"\b(?:commercial\s+vehicle|vehicle|vehical|vehicel|vahikal|vihikal|vhikal|vikal|bhikal|vekal|gaadi|gadi|truck|bus|tempo|pick\s*up|tractor|trector|bike|two\s*wheeler|scooter|motor\s*cycle|auto)"),
    ("education", r"\b(?:education|study|student|padhai|padhaai)"),
    ("gold", r"\b(?:gold|sona|sone)"),
    ("home", r"\b(?:home|housing)"),
    ("payday", r"\b(?:pay\s*-?\s*day|pede|pedhe|pethe|peyday|pedey)"),
    ("salary", r"\b(?:salary|sailri|salri)"),
    ("personal", r"\b(?:personal|parsanal|persnal|pursonal|pesonal)"),
)
_OTHER_DETAIL = (r"\b(?:document\w*|kagaz\w*|kaagaz\w*|papers?|interest|byaaj|byaj|rate|cibil|sibil|civil|score|emi|kist|fees?|charge\w*|eligib\w*|patrata|yogyata|criteria|shart\w*|age|umar|umra|income|kamai|"
                 r"kitn\w*|percent|pratishat|time|din|ghante|branch\w*|address|saal|guarantor|zamanat\w*|process|kaise|band|foreclos\w*|insurance|late|bounce|itr|patta|registry|"
                 r"kaun|kon|apply|who|minimum|require[ds]?|requirement|eligible|zaroori|zaruri|jaruri|jaroori|profit|munafa|munafe|loss|ghaata|zameen|jameen|plot|hona|honi|chal\s+rah\w*|bacha|baaki|baki|already|pehle|pahle|status|number)\b")
_ASKS_LOAN = (r"\b(?:dete|deti|deta|milta|milti|milega|milegi|available|karte\s+ho|karti\s+ho|karte\s+hain|offer|provide|do\s+you|baare|bare|jankari|jaankari|details?|batao|bataiye|bataye|"
              r"samjha\w+|about|kya\s+hai|kya\s+hota|hota\s+hai\s+kya|hai\s+kya|hai\s+aapke|rakhte)\b|\bbata\s+d\w+")
_WANTS_LOAN = r"\b(?:chahiye|chaahiye|chahie|chaiye|chahiya|joiye|chaije|lena|leni|lene|karwana|karana|karvana|need|want)\b"


def loan_named(text: str) -> str:
    """The kind of loan named in the sentence ("" when none, or more than one)."""
    low = re.sub(r"\b(?:loan|lone)\s+against\s+(?:my\s+)?property\b", "property loan", text.lower())
    found = [kind for kind, word in _LOAN_NAMES if re.search(word + _LOAN_TAIL, low)]
    if "construction" in found and "home" in found:
        found.remove("home")
    if "car" in found and "vehicle" in found:
        found.remove("vehicle")
    return found[0] if len(set(found)) == 1 else ""


def loan_talk(text: str, asked=None):
    """("ask", kind) = do you give it / tell me about it; ("want", kind) = I want it; None = something else about it."""
    low = text.lower().strip()
    chosen = re.search(r"\b(payday|pay\s*day|personal|salary|business|vehicle|gold|home|property|construction)\s+(?:wala|vala|waala|vaala|wali|vali)\s+(?:hi\s+)?(?:loan\s+)?(?:hi\s+)?(?:chahiye|chaahiye|chahie|lena)", low)
    if chosen and not re.search(r"\b(?:nahi\s+chahiye|kya|kaise|kitn\w*)\b|\?", low):
        return "want", chosen.group(1).replace(" ", "").replace("pay day", "payday")
    kind = loan_named(text)
    if not kind and asked == "loan_type" and len(low.split()) <= 2:         # asked "which loan?", the name alone is the answer
        kind = loan_named(low.strip(" .!?") + " loan")
    if not kind or re.search(_OTHER_DETAIL, low) or re.search(r"\d|\b(?:lakh|laakh|hazaar|hazar|crore|karod)\b", low) or len(low.split()) > 16:
        return None
    wants = re.search(_WANTS_LOAN, low) is not None
    if re.search(_ASKS_LOAN, low) or (("?" in low or re.search(r"\bkya\b", low)) and not wants):
        return "ask", kind
    if re.search(r"\b(?:nahi|nahin|nai|not|no|mat)\b|नहीं", low) or re.search(r"\bkya\b", low):
        return None
    if wants or (asked == "loan_type" and len(low.split()) <= 4):
        return "want", kind
    return None


def noted_line(kind: str, again: bool) -> str:
    return f"जी, {LOANS[kind][0]} पहले से नोट है।" if again else f"जी, {LOANS[kind][0]} नोट कर लिया।"


LOAN_DOCS_LINE = "जी, इस लोन के लिए कौन से डॉक्यूमेंट लगेंगे, इसकी पक्की लिस्ट टीम बताएगी।"


def asks_loan_documents(text: str) -> str:
    """The kind of loan whose documents are asked for ("" otherwise). The saved document list is the personal loan's."""
    low = text.lower()
    kind = loan_named(text)
    return kind if kind in ("business", "vehicle", "car", "construction", "property", "home", "gold") and _has(r"\b(?:document\w*|kagaz\w*|kaagaz\w*|kagaj\w*|papers?)\b", low) else ""


# ------------------------------------------------------------------ never ask again for what was told (owner's call, 2026-12-01)
ASK_ME_LINE = "जी ज़रूर, मैं पूछती हूँ।"
INTERN_LINE = "ठीक है जी, इंटर्नशिप में महीने का कितना स्टाइपेंड मिलता है?"
PHONE_KEPT_LINE = "ठीक है जी, आपका नंबर नोट कर लिया है।"


def asks_ask_me(text: str) -> bool:
    """"aap puch lo, main bata dungi", "aapko kya details chahiye aap puch lo" -> she asks her next question."""
    low = text.lower()
    return _has(r"\b(?:puch|pooch|puchh|poochh)\s*(?:lo|lijiye|lijie|o|iye|ie|ho)\b|\b(?:puchiye|poochiye|puchiyega)\b|\bask\s+(?:me\s+)?(?:your\s+)?questions?\b", low) \
        and _has(r"\b(?:aap|aapko|aapke|apne|aapne|tum|you|questions?|sawaa?l|details?)\b", low) and _has(r"\b(?:main|mai|bata\w*|answer|jawab|dungi|dunga|de\s+det[ie]|questions?|sawaa?l|details?|jaa?nkari|lo)\b", low) \
        and not _has(r"\bmat\b.{0,12}\b(?:puch|pooch)|\b(?:puch|pooch)\w*\s+(?:nahi|nahin|mat)\b|\b(?:nahi|nahin)\s+(?:puch|pooch)", low)


def simple_purpose(text: str) -> str:
    """At "what is the loan for?": "mera personal kaam hai", "family ke liye", "koi kaam hai uske liye" -> "personal use"; "" otherwise."""
    low = text.lower()
    if "?" in low or _has(r"\b(?:kya|kaise|kyun|kyu|kab|kitn\w*|kaun|batao|bataiye|nahi|nahin|nai|lakh|laakh|hazaar|hazar|chal\s+rah\w*|branch|interest|emi|document\w*)\b|\d", low):
        return ""
    if _has(r"\b(?:personal|parsanal|persnal|family|ghar\s+(?:ka|ke|pe|mein)|apn[aei])\b.{0,25}\b(?:kaam|kam|zaroorat|zarurat|jarurat|use|liye|kharch\w*|problem)\b|\b(?:koi|kuch|apna|mera)\s+(?:\w+\s+){0,2}(?:kaam|zaroorat|zarurat|jarurat)\b|\b(?:personal|family)\s*(?:use|reason|purpose)?\W*$", low):
        return "personal use"
    return ""


def recall(text: str, v: dict, name_hi: str, phone: str = "") -> list:
    """"aapne mera naam kya save kiya?", "maine kitna loan bataya, bhool gaye?": what is noted, read back."""
    low = text.lower()
    if _has(r"\bchal\s+(?:raha|rahi|rha|rhi)\b|\b(?:batana|bolna|batane)\s+(?:main\s+)?bhool|\b(?:main|mai|mein)\b.{0,25}\bbhool\b", low):
        return []                                          # the customer forgot to mention something (often a running loan)
    asked_back = _has(r"\b(?:save[d]?|note[d]?|likh\w*|rakh\w*)\b|\baap\b.{0,20}\bbhool|\bbhool\s+ga\w*\s+kya\b|\byaad\b|\bnaam\b.{0,12}\bsuna\b|\bsuna\b.{0,12}\bnaam\b", low) or _has(r"\b(?:maine|mene|main\s+ne)\b.{0,30}\b(?:kitn\w*|kya|konsa|kaunsa)\b.{0,30}\b(?:bola|bataya|kaha)\b", low)
    if not asked_back or not _has(r"\b(?:kya|kis|kitn\w*|kaun\w*|konsa|batana|batao|bataiye|bata\s+d\w+|gaye|gae|gayi|what|which|how much)\b|\?", low):
        return []
    amount, number = v.get("loan_amount"), v.get("phone") or phone
    lines = {"name": f"जी, आपका नाम {name_hi} नोट है।" if name_hi else "", "amount": f"जी, आपने {amount} रुपये का लोन बताया था, वो नोट है।" if amount else "",
             "phone": f"जी, आपका नंबर {number} नोट है।" if number else ""}
    if _has(r"\b(?:naam|name)\b", low):
        wanted = ["name"]
    elif _has(r"\b(?:number|nambar|mobile|phone)\b", low):
        wanted = ["phone"]
    elif _has(r"\b(?:rupa?ye|rupaya|rupee|rakam|amount|loan|paise|paisa)\b", low):
        wanted = ["amount"]
    else:
        wanted = ["name", "amount", "phone"]
    return [lines[k] for k in wanted if lines[k]]


_RE_ASKING = r"(?:आपकी सैलरी कितनी है|आपको कितने पैसे चाहिए|आपको कितने पैसे|आप क्या काम करते हैं)"


ALREADY_LINE = "माफ़ कीजिए, जो आपने बताया वो नोट है।"
SAME_NUMBER_LINE = "जी, यही नंबर नोट है।"


def says_already_told(text: str) -> bool:
    """"bataya to sahi maine aapko abhi", "abhi to bataya tha" -> she must not ask for it again."""
    low = text.lower().strip(" .!?")
    return len(low.split()) <= 12 and _has(r"\b(?:bata\w*|bola|bol\s+diya|de\s+diya|diya)\s+(?:to|toh)\b|\b(?:abhi|pehle|pahle)\s+(?:hi\s+)?(?:to|toh)\s+(?:\w+\s+){0,3}(?:bata\w*|bola|diya)|\b(?:already|pehle\s+hi)\s+(?:\w+\s+){0,3}(?:bata\w*|bola|told|gave)\b|\bi\s+(?:already\s+)?(?:told|gave)\s+(?:you|it)\b", low) \
        and not _has(r"\b(?:nahi|nahin|galat|kya|kitn\w*)\b", low)


def drop_reasking(reply: str) -> str:
    """Some saved answers end by asking for salary or amount; the form asks each thing once, so that sentence is left out."""
    parts = re.split(r"(?<=[।?!])\s+", reply)
    kept = [p for p in parts if not (re.search(_RE_ASKING, p) and re.search(r"बता दीजिए", p))]
    return " ".join(kept) if kept else reply


# ------------------------------------------------------------------ the three loans, payday questions, "what were you asking?" (owner's call, 2026-12-01)
DIFF_LINE = "जी, पर्सनल लोन में कुछ गिरवी नहीं रखना पड़ता और उसे ईएमआई में चुकाते हैं। पेडे और सैलरी लोन की पूरी शर्तें अभी पक्की नहीं हैं, इसलिए तीनों का सही फ़र्क टीम आपको बताएगी।"
WAS_ASKING_LINE = "जी, मैं ये पूछ रही थी।"
SHORT_LOAN_LINES = {
    ("payday", "docs"): "पेडे लोन के डॉक्यूमेंट की पक्की लिस्ट टीम बताएगी।", ("salary", "docs"): "सैलरी लोन के डॉक्यूमेंट की पक्की लिस्ट टीम बताएगी।",
    ("payday", "terms"): "पेडे लोन की पूरी शर्तें टीम बताएगी।", ("salary", "terms"): "सैलरी लोन की पूरी शर्तें टीम बताएगी।",
}


def asks_loan_difference(text: str) -> bool:
    """"salary, payday aur personal loan mein kya fark hai?", "teeno loans mein kya fark hai?" """
    low = text.lower()
    if not _has(r"\b(?:fark|farak|farq|phark|antar|difference|differnce)\b", low) or _has(r"\b(?:flat|reducing|secured|unsecured|fixed|floating|applicant|guarantor|cibil|apr|card)\b", low):
        return False
    named = sum(_has(p, low) for p in (r"\bpersonal\b", r"\b(?:payday|pay\s+day|pede)\b", r"\bsalary\b"))
    return named >= 2 or _has(r"\b(?:teen|teeno|teenon|tino|tinon|three|in\s+teen)\b", low)


def asks_what_was_asked(text: str) -> bool:
    """"aap kya puch rahe the?", "aap jo puch rahe the, poochhie" """
    low = text.lower()
    return _has(r"\b(?:aap|tum)\b.{0,30}\b(?:kya|jo)\s+(?:\w+\s+)?(?:puch|pooch|puchh|poochh)\w*\s+(?:rah\w*\s+)?(?:the|thi|tha)\b|\bwhat\s+(?:were\s+you\s+asking|did\s+you\s+ask)\b", low)


def short_loan_question(text: str):
    """A question about what a payday or salary loan needs (its terms are not published): (kind, [lines]) or None."""
    low = text.lower()
    kind = "payday" if _has(r"\b(?:payday|pay\s*-?\s*day|pede|peyday)\b", low) else "salary" if _has(r"\bsalary\s+(?:loan|lone)\b", low) else ""
    if not kind or asks_loan_difference(low):
        return None
    cibil_asked = _has(r"\b(?:cibil|sibil|civil|score)\b", low)
    docs = _has(r"\b(?:document\w*|kagaz\w*|kaagaz\w*|kagaj\w*|papers?)\b", low)
    terms = _has(r"\b(?:minimum|eligib\w*|criteria|patrata|yogyata|shart\w*|requirement\w*)\b", low)
    if not (cibil_asked or docs or terms) or not _has(r"\?|\b(?:kya|kitn\w*|kaun\w*|batao|bataiye|bata|puch\w*|pata|what|which|how)\b", low):
        return None
    return kind, cibil_asked, docs, terms


def wants_short_loan(text: str) -> str:
    low = text.lower()
    found = re.search(r"\b(?:mujhe|muje|hame|hamein)\s+(?:\w+\s+){0,2}?(payday|pay\s+day|pede)\s+(?:wala\s+|vala\s+)?(?:loan\s+)?(?:chahiye|chaahiye|chahie)", low) or \
        re.search(r"\b(?:mujhe|muje|hame|hamein)\s+(?:\w+\s+){0,2}?(salary)\s+(?:loan)\s+(?:chahiye|chaahiye|chahie)", low)
    return ("payday" if found.group(1) != "salary" else "salary") if found else ""


def several_amounts(text: str) -> list:
    """"ek das lakh ka hai aur ek bis lakh ka hai" -> [1000000, 2000000]; [] when only one amount is said."""
    import flow

    pieces = re.split(r"\b(?:aur|and|plus)\b|,", text.lower())
    found = []
    for piece in pieces:
        m = re.search(r"((?:\d+(?:\.\d+)?|[a-z]+)\s+(?:lakh|laakh|lac|hazaar|hazar|crore|karod))\b", piece)
        if m:
            value = flow.parse_amount(m.group(1), minimum=100)
            if value:
                found.append(value)
    return found if len(found) > 1 else []


MANY_RUNNING_LINE = "ठीक है जी, मैंने नोट कर लिया कि आपके लोन अभी चल रहे हैं।"


PROBLEM_LINE = "जी, इसमें कोई दिक्कत होगी या नहीं, ये आपकी पूरी जानकारी देखकर टीम बताएगी।"


def latest_running_word(text: str) -> str:
    """"Nahi, loan nahi chal raha. Haan haan, ek loan chal raha hai": two sentences about the running loan that disagree are a
    correction, so the earlier one is dropped. Anything else comes back unchanged."""
    import edits
    parts = [p for p in re.split(r"(?<=[.?!।])\s+", text) if p.strip()]
    said = []
    for p in parts:
        low = p.lower()
        if re.search(edits._NOT_RUNNING, low) or not_running_statement(p):
            said.append("no")
        elif re.search(edits._RUNNING, low) and "?" not in p:
            said.append("yes")
        else:
            said.append(None)
    last = next((s for s in reversed(said) if s), None)
    if not last or not any(s and s != last for s in said):
        return text
    return " ".join(p for p, s in zip(parts, said) if not s or s == last)


def running_loan_worry(text: str) -> bool:
    """"mera ek loan chal raha hai, kuch dikkat to nahi hogi": the running loan, and whether it is a problem."""
    low = text.lower()
    return _has(r"\b(?:loan|emi|kist)\b.{0,40}\bchal\s+(?:raha|rahi|rha|rhi)\b", low) \
        and _has(r"\b(?:koi|kuch)\s+(?:problem|dikkat|pareshani|issue)\b.{0,25}\b(?:hogi|hoga|aayegi|aaegi)\b", low)


def asks_any_problem(text: str) -> bool:
    """A bare "koi problem to nahi hogi na?" """
    low = text.lower().strip(" .!?")
    return len(low.split()) <= 9 and _has(r"^(?:to\s+|toh\s+|accha\s+|aur\s+|ok\s+)?(?:isme\s+|iss?e\s+)?(?:mujhe\s+)?(?:koi\s+)?(?:problem|dikkat|pareshani|issue)\s+(?:to\s+|toh\s+)?(?:nahi|nahin|nai)\s+(?:hogi|hoga|aayegi|aaegi|hai)(?:\s+(?:na|kya))?$|^(?:koi\s+)?(?:problem|dikkat)\s+(?:hogi|hai|aayegi)\s+(?:kya|to\s+nahi)$", low)


def wants_a_number(text: str) -> bool:
    """"mujhe aapka number chahiye", "<someone> sir ka number do": only the company's toll-free number is ever given."""
    low = text.lower()
    return _has(r"\b(?:number|nambar|no\.)\b", low) and _has(r"\b(?:chahiye|chaahiye|chahie|do|dijiye|dena|de\s+do|batao|bataiye|milega|share)\b", low) \
        and _has(r"\b(?:aapka|aapke|aapki|sir|madam|manager|company|office|branch|baithak|officer|team)\b", low) \
        and not _has(r"\b(?:mera|meri|mere|apna|loan\s+account|account|lakh|cibil|score|registration)\b", low)


def all_lines() -> list:
    return [PROBLEM_LINE, MANY_RUNNING_LINE, DIFF_LINE, WAS_ASKING_LINE, *SHORT_LOAN_LINES.values(), ALREADY_LINE, SAME_NUMBER_LINE, ASK_ME_LINE, INTERN_LINE, PHONE_KEPT_LINE, LOAN_DOCS_LINE, *(noted_line(k, a) for k, v in LOANS.items() if v[1] for a in (False, True)), *(x for v in LOANS.values() for x in (v[3], v[4]) if x), ITR_LINE, VISIT_HOME_LINE, PATTA_LINE, ONLY_ID_LINE, *LATER_LINES.values(), WANT_OR_RUNNING_LINE, TOWN_LINE, OPEN_DAYS_LINE, TIMING_LINE, SUNDAY_LINE, VISIT_LINE, TWO_CITIES_LINE, HEARD_BUSINESS_LINE, INVITE_LINE, RESUME_LINE, RANGE_LINE, EMI_LINE, SAY_AGAIN_LINE] + CONTACT_LINES + [WEBSITE_LINE] + ([local_fact("owner")] if local_fact("owner") else [])


# words every sentence has: sharing only these with a saved question does not make them about the same thing
_COMMON = set("""aap aapka aapki aapke apka apki apke main mai mera meri mere mujhe muje hum hame humein tum tumhara kya kyu kyun kyon kaise kaisa kaisi kab kahan kaha kidhar kitna kitni kitne
kaun kon kis kisi koi kuch kuchh woh wo voh yeh ye yah is us isme ismein usme uska uski unka iska iski jo jis jaise waise aise bhi hi to toh na nahi nahin haan han ji sir madam
hai hain he ho hoon hun hu tha thi the hoga hogi honge hota hoti hote raha rahi rahe rha rhi rhe kar karo karna karni karne karta karti karte kiya kiye kijiye de do den dena deta deti dete dijiye diya
le lo lena leni lete liya liye ke ki ka ko se me mein par pe aur ya lekin magar phir fir ab abhi agar kyunki isliye bata batao bataiye bataye batana bataya btao bol bolo bolna bolte boliye bola bolti
kaha kahna kehna sun suno sunna sunte pooch poochh poocha pucha puchna poochna baat baatein jaan jaana jaanna janna chahiye chahie chaiye sakta sakti sakte paas pass saath wala wali vala vali
matlab sawal sawaal savaal jawab javab javaab jawaab accha acha achha theek thik sahi galat ek aur do teen sab bahut thoda zara jara please pls ok okay hello namaste you your the a an is are am do does can will what how why
when where which who tell me my i we it this that there of to in on for and or not no yes""".split())


def shares_topic(text: str, entry: dict) -> bool:
    """A weakly matched saved answer is used only if the sentence has a real topic word of that question."""
    mine = {w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in _COMMON}
    if not mine:
        return False
    theirs = {w for ex in entry.get("examples", []) for w in re.findall(r"[a-z]{3,}", ex.lower()) if w not in _COMMON}
    return any(a == b or (len(a) >= 5 and len(b) >= 5 and a[:5] == b[:5]) for a in mine for b in theirs)


_WRONG_ANSWER = (r"\b(?:galat|wrong)\s+(?:ja[vw]aa?b|answer|reply|bata\w*|bol\w*)|\bjo\s+(?:maine|mene|main\s+ne)\s+(?:poocha|pucha|puchha|poochha)\b[^.?]{0,30}\b(?:jawab|bata|batao|bataiye|uska)"
                 r"|\b(?:maine|mene)\s+(?:kuch\s+(?:aur|or)|ye\s+nahi|yeh\s+nahi|woh\s+nahi)\s+(?:poocha|pucha|puchha|poochha|kaha|bola)|\bmera\s+(?:matlab|sawaa?l)\s+(?:woh|wo|ye|yeh)\s+nahi")
_LISTENING_CHECK = r"\b(?:aap\s+)?(?:sun|suun)\s+(?:rahe|rahi|rhe|rhi|pa\s+rahe|paa\s+rahe|pa\s+rahi)\s+(?:ho|hain|hai)\b|\bsunai\s+(?:de|aa)\s+rah"


def says_wrong_answer(text: str) -> bool:
    if _has(r"\b(?:maine|mene|main\s+ne|mainne)\b[^.?]{0,30}\b(?:galat|galti|wrong)\b|\bgalti\s+se\b", text):        # "maine galat bola tha": THEY correct themselves
        return False
    return _has(_WRONG_ANSWER, text) or says_i_asked(text)


def asks_if_listening(text: str) -> bool:
    return len(text.split()) <= 10 and _has(_LISTENING_CHECK, text)
