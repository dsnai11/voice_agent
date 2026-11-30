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
    parts = [p for p in re.split(r"[,.;]|\b(?:but|lekin|magar|jabki)\b", low) if p.strip()]
    for i, part in enumerate(parts):
        if re.search(r"\b(?:business|bijness|bizness|dukaan|dukan|shop|factory|vyapar|dhandha)\b", part):
            for piece in (part, parts[i + 1] if i + 1 < len(parts) else ""):
                if re.search(r"\b(?:mein|me|main|may|in)\b", piece):
                    after = re.split(r"\b(?:business|bijness|bizness|dukaan|dukan|shop|factory|vyapar|dhandha)\b", piece)
                    for chunk in (after[-1], piece):                   # the place named after the word "business" comes first
                        place = branches.find_place(chunk)
                        if place:
                            return place[0]
                        state = branches.find_state(chunk)
                        if state:
                            return state
    return ""


# question -> the approved answer that belongs to it (None = nothing approved: she says the team will confirm)
_TOPICS = (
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


def topic_of(text: str):
    """(True, answer id or None) for a question of one of the kinds above, else (False, None). Only for questions."""
    low = text.lower()
    hit, key = english_topic(text)
    if hit:
        return hit, key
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
ruko rehne sa naa na kai kain kayi kaain koni nathi biju bija doosra dusra puchvu puchvanu poochvu poochvanu puchhvu puchhno puchhnu poochhno pucchno joiti joitu zarur zaroor jaroorat anything ask want to any question questions have dont don't do not i've ive ruko rehne zaroorat zarurat jarurat madad help information jankari samajh gaya aa""".split())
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


_OWNER = (r"\b(?:company|compani|kampani|laxmi\s+india|lakshmi\s+india|lifc|iska|uska|iske|aapke\s+yahan)\b[^.?]{0,30}\b(?:owner|ownar|onar|oner|maalik|malik|founder|promoter|sansthapak)\b"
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


def all_lines() -> list:
    return [INVITE_LINE, RESUME_LINE, RANGE_LINE, EMI_LINE, SAY_AGAIN_LINE] + CONTACT_LINES + [WEBSITE_LINE] + ([local_fact("owner")] if local_fact("owner") else [])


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
    return _has(_WRONG_ANSWER, text)


def asks_if_listening(text: str) -> bool:
    return len(text.split()) <= 10 and _has(_LISTENING_CHECK, text)
