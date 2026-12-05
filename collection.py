"""DEMO collection calls: Ria reminds a demo-CRM customer about a due EMI and notes the answer.

The conversation is fixed (no language model): every sentence Ria can say is listed here, so she answers quickly and never invents
an amount, a charge or a promise. Rules kept in code:
  * No loan detail is said until the person confirms they are the customer. Another person hears nothing about the loan.
  * No threats, no waiver, no new due date is promised; charges and settlement are left to the team or branch.
  * "Do not call me" and disputes are noted and the call ends politely.
Results go to demo_crm/results.json only (never into the company's lead or query sheets).
"""
import json
import os
import re
import threading
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
CUSTOMERS_FILE = os.path.join(HERE, "demo_crm", "customers.json")
RESULTS_FILE = os.path.join(HERE, "demo_crm", "results.json")
_LOCK = threading.Lock()

OUTCOMES = {"promise_to_pay": "Promised to pay", "paid_claimed": "Says already paid (team to check)", "hardship": "Money problem (team to follow up)",
            "debit_issue": "EMI not debited (team to check)", "callback": "Asked to be called back", "wrong_person": "Wrong person",
            "not_available": "Customer not available", "dispute": "Disputes the loan or amount", "stop_calling": "Asked not to be called",
            "team_followup": "Team to follow up", "incomplete": "Call ended early", "complaint": "Complaint or conduct problem (senior to call back)"}


def customers() -> list:
    with open(CUSTOMERS_FILE, encoding="utf-8") as f:
        return json.load(f)


def customer(cid: str):
    return next((c for c in customers() if c["id"] == cid), None)


def results() -> list:
    try:
        with open(RESULTS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def lines(c: dict) -> dict:
    """Everything Ria can say to this customer."""
    n = c["name"]
    emi = f"आपकी लोन की किस्त {c['emi']} रुपये की, जिसकी तारीख़ {c['due']} थी, अभी बाकी दिख रही है।"
    ask_date = "आप किस तारीख़ तक किस्त जमा कर पाएँगे?"
    ask_paid = "क्या आपने ये किस्त जमा कर दी है?"
    return {
        "opening": f"नमस्ते, मैं रिया बोल रही हूँ, लक्ष्मी इंडिया फाइनेंस लिमिटेड से। क्या मेरी बात {n} जी से हो रही है?",
        "who_before": f"जी, मैं रिया बोल रही हूँ, लक्ष्मी इंडिया फाइनेंस से। क्या आप {n} जी बोल रहे हैं?",
        "who_after": "जी, मैं रिया बोल रही हूँ, लक्ष्मी इंडिया फाइनेंस से। " + ask_paid,
        "robot": f"जी, मैं रिया हूँ, कंपनी की ऑटोमेटेड असिस्टेंट। क्या आप {n} जी बोल रहे हैं?",
        "robot_after": "जी, मैं रिया हूँ, कंपनी की ऑटोमेटेड असिस्टेंट। " + ask_paid,
        "confirm_again": f"माफ़ कीजिए, क्या आप {n} जी बोल रहे हैं? कृपया हाँ या ना बताइए।",
        "wrong_person": "माफ़ कीजिए, आपको तकलीफ़ हुई। धन्यवाद।",
        "ask_when_available": f"कोई बात नहीं जी। {n} जी से किस समय बात हो सकती है?",
        "available_noted": "ठीक है जी, मैंने टीम तक पहुँचा दिया है। धन्यवाद।",
        "emi_info": f"धन्यवाद {n} जी। {emi} {ask_paid}",
        "emi_repeat": f"जी, {emi} {ask_paid}",
        "ask_paid_again": f"माफ़ कीजिए, मैं ठीक से समझ नहीं पाई। {ask_paid}",
        "ask_paid_detail": "धन्यवाद जी। आपने किस तारीख़ को और किस तरीक़े से किस्त जमा की थी? रसीद नंबर या ट्रांज़ैक्शन रेफ़रेंस नंबर भी बता दीजिए।",
        "paid_noted": "ठीक है जी, मैंने टीम तक पहुँचा दिया है। टीम आपका अकाउंट चेक करके कन्फ़र्म करेगी।",
        # not paid yet: authoritative wording (owner's choice, 2026-11-26) - direct, states possible consequences as "may"; no threat, no insult
        "ask_date": f"{n} जी, आपकी किस्त की तारीख़ निकल चुकी है और किस्त अभी तक जमा नहीं हुई है। इसे तुरंत जमा करना होगा। देरी से लेट चार्ज लग सकता है और आपके सिबिल स्कोर पर असर पड़ सकता है। बताइए, आप किस तारीख़ को जमा करेंगे?",
        "ask_date_again": f"{n} जी, टालने से काम नहीं चलेगा। मुझे अभी एक पक्की तारीख़ चाहिए। आप ये किस्त किस तारीख़ को जमा करेंगे?",
        "hardship_ask": f"जी, मैं समझ सकती हूँ। {ask_date}",
        "hardship_noted": "ठीक है जी, आपकी परेशानी टीम तक पहुँचा दी है। हमारी टीम आपसे बात करेगी।",
        "debit_ask": "जी, किस्त आपके बैंक अकाउंट से कटती है। कृपया अकाउंट में पूरा बैलेंस रखिए, टीम चेक करके बताएगी। आप किस तारीख़ तक बैलेंस रख पाएँगे?",
        "promise_noted": "ठीक है, आपकी बताई हुई तारीख़ ले ली है। ध्यान रखिए, उस दिन तक किस्त ज़रूर जमा होनी चाहिए।",
        # C1-C6: wording approved by the owner on 2026-11-27; Ria answers and then asks for the payment date again
        "deposited_today": f"जी, बैंक किस समय किस्त काटेगा, ये मैं पक्का नहीं बता सकती। अगर पैसा बैंक की कोशिश के बाद जमा हुआ है, तो किस्त बाउंस हो सकती है। अकाउंट में पूरा बैलेंस रखिए, और आज ही ब्रांच से सही जानकारी ले लीजिए। {ask_date}",
        "penalty_waiver": f"जी, चार्ज हटाने या कम करने का वादा मैं नहीं कर सकती। आपकी बात मैं टीम तक पहुँचा रही हूँ, टीम या ब्रांच इसे देखेगी। {ask_date}",
        "penalty": f"जी, चार्ज कितना है और क्यों लगा है, ये आपका लोन अकाउंट देखकर ही बताया जा सकता है। ब्रांच से आप पूरा हिसाब ले सकते हैं। {ask_date}",
        "no_loan_number": "कोई बात नहीं जी। लोन किसके नाम पर है, और आपका रजिस्टर्ड मोबाइल नंबर क्या है, ये बता दीजिए। मैं टीम तक पहुँचा रही हूँ।",       # waits for the answer; the date is asked after it
        "after_details": f"जी। {ask_date}",
        "pay_branch": f"जी, आप ब्रांच में जाकर जमा कर सकते हैं, और रसीद ज़रूर लीजिए। बिना रसीद के किसी को पैसे मत दीजिए। {ask_date}",
        "noc_pending": f"जी, आपकी रिक्वेस्ट टीम तक पहुँचा रही हूँ। टीम या ब्रांच आपका अकाउंट और बाकी चार्ज चेक करके एन ओ सी की स्थिति बताएगी। {ask_date}",
        "how_pay": f"जी, किस्त जमा करने का सही तरीक़ा आपकी ब्रांच बता देगी, आप ब्रांच में जाकर भी जमा कर सकते हैं। {ask_date}",
        "other_question": f"जी, इसकी सही जानकारी हमारी टीम आपको देगी। {ask_date}",
        # A1-A5
        "call_hours": "जी, हम सिर्फ़ सुबह आठ बजे से शाम सात बजे के बीच कॉल करते हैं। आप जिस टाइम पर बात करना चाहें वो बता दीजिए, मैं टीम तक पहुँचा रही हूँ।",
        "family_calls": f"जी, आपकी बात टीम तक पहुँचा रही हूँ, टीम इसे देखेगी। हमारी कोशिश आपसे ही आपकी किस्त के बारे में बात करने की रहती है। {ask_date}",
        "harassment": _bank("harassment", "जी, आपको जो परेशानी हुई उसके लिए सॉरी। मैं इसे अभी टीम तक पहुँचा रही हूँ और सीनियर से आपको कॉलबैक करवाती हूँ।"),
        "home_visit": f"जी, इस बारे में मैं यहाँ कुछ पक्का नहीं बोल सकती। टीम आपसे बात करके बताएगी। {ask_date}",
        "complaint_escalation": _bank("complaint_escalation", "जी, आप टोल-फ्री नंबर एक आठ शून्य शून्य, एक दो एक, सात सात चार सात पर शिकायत दर्ज करा सकते हैं।"),
        # B1-B15
        "emi_due": _bank("emi_due_date", "जी, ईएमआई आमतौर पर हर महीने की पाँच तारीख को देय होती है, और सही तारीख आपके लोन एग्रीमेंट में लिखी होगी।") + " " + ask_date,
        "bounce_why": "जी, आमतौर पर ऐसा तब होता है जब किस्त की तारीख़ पर अकाउंट में पूरा बैलेंस न हो या बैंक की तरफ़ से कोई दिक्कत हो। सही वजह टीम आपका अकाउंट देखकर बताएगी। आप किस तारीख़ तक बैलेंस रख पाएँगे?",
        "mandate_change": f"जी, बैंक अकाउंट बदलने पर नया मैंडेट देना पड़ सकता है। आपकी रिक्वेस्ट टीम तक पहुँचा रही हूँ, टीम या ब्रांच आपको प्रोसेस बताएगी। तब तक आप ब्रांच में किस्त जमा कर सकते हैं। {ask_date}",
        "debited_missing": "जी, मैं इसे टीम तक पहुँचा रही हूँ, टीम बैंक से मिलान करके चेक करेगी। पेमेंट का मैसेज या रेफ़रेंस नंबर आपके पास हो तो ब्रांच में दिखा दीजिए।",
        "account_info": f"जी, ये आपका लोन अकाउंट देखकर ही बताया जा सकता है। आपकी रिक्वेस्ट टीम तक पहुँचा रही हूँ, टीम या ब्रांच पूरा हिसाब बता देगी। {ask_date}",
        "receipt_cheque": f"जी, ब्रांच में जमा करने पर रसीद ज़रूर लीजिए। चेक या कैश का सही तरीक़ा ब्रांच बता देगी। ऑनलाइन पेमेंट का कन्फ़र्मेशन मैसेज संभाल कर रखिए। {ask_date}",
        "branch_contact": f"जी, आप टोल-फ्री नंबर एक आठ शून्य शून्य, एक दो एक, सात सात चार सात पर बात कर सकते हैं, वहाँ ब्रांच और अधिकारी की जानकारी मिल जाएगी। {ask_date}",
        "extension": "जी, समय, आधी किस्त, तारीख़ बदलने या सेटलमेंट का फ़ैसला मैं यहाँ नहीं कर सकती। आपकी रिक्वेस्ट टीम तक पहुँचाकर कलेक्शंस टीम आपसे बात करेगी। आपको किस दिन और किस टाइम पर कॉल करवा दूँ?",
        "credit_impact": f"जी, किस्त समय पर न भरने का असर क्रेडिट रिपोर्ट पर पड़ सकता है, क्योंकि कंपनी की जानकारी क्रेडिट ब्यूरो को जाती है। सही समय टीम बताएगी। {ask_date}",
        "legal_unsure": f"जी, इस बारे में मैं यहाँ कुछ पक्का नहीं बोल सकती, ये आपके लोन एग्रीमेंट और अकाउंट पर निर्भर करता है। टीम आपसे बात करेगी। {ask_date}",
        "foreclosure": "जी, लोन जल्दी बंद करने पर चार्ज लग सकता है। सही रकम और पेपर्स की जानकारी टीम या ब्रांच बताएगी। मैं कॉलबैक टीम तक पहुँचा रही हूँ, किस टाइम पर करवाऊँ?",
        "rc_papers": f"जी, पेपर्स की स्थिति टीम या ब्रांच आपका अकाउंट देखकर बताएगी। आप किस तारीख़ तक बकाया किस्त जमा कर पाएँगे?",
        "emergency": _bank("hardship", "समझ सकती हूँ जी, कभी-कभी ऐसा हो जाता है। मैं कोई दबाव नहीं डाल रही, बस बताइए किस दिन और किस टाइम पर टीम से बात करवा दूँ?"),
        "other_loan": "जी, नए लोन के लिए आपकी रिक्वेस्ट टीम तक पहुँचा रही हूँ, टीम आपसे बात करेगी। फ़िलहाल बकाया किस्त का ध्यान रखिए।",
        **{f"promise_{key}": f"ठीक है, मैंने टीम तक पहुँचा दिया है कि आप {words} किस्त जमा करेंगे। {_REMIND}" for key, words in WHEN_WORDS.items()},
        "promise_plain": f"ठीक है, आपकी बात टीम तक पहुँचा दी है। {_REMIND}",
        "ask_callback": "कोई बात नहीं जी। मैं आपको किस समय कॉल करवाऊँ?",
        "callback_noted": "ठीक है जी, टीम आपको उसी समय कॉल करेगी।",
        "dispute_noted": "जी, आपकी बात टीम तक पहुँचा दी है। टीम आपका अकाउंट चेक करके आपसे संपर्क करेगी।",
        "restructure": f"जी, लोन री-स्ट्रक्चर करने या अवधि बढ़ाने के लिए अकाउंट की पात्रता देखनी होती है। {_team('restructure')}",
        "calls_complaint": f"बार-बार कॉल आने के लिए माफ़ी चाहती हूँ। आपकी शिकायत टीम तक पहुँचाऊँगी। {_team('calls_complaint')}",
        "agent_ask": "जी, इस असुविधा के लिए माफ़ी चाहती हूँ। आपने किसे और किस तारीख़ को कैश दिया था?",
        "agent_done": f"ठीक है जी, आपकी शिकायत टीम तक पहुँचाऊँगी। {_team('agent_done')}",
        "new_mandate": f"जी, नया बैंक मैंडेट अपडेट करवाने के लिए टीम प्रोसेस बताएगी। {_team('new_mandate')}",
        "date_change": f"जी, किस्त की तारीख़ बदल सकती है या नहीं, ये मैं यहाँ तय नहीं कर सकती। {_team('date_change')}",
        "govt_waiver": f"जी, इसकी पुष्टि मैं नहीं कर सकती, टीम आपको सही जानकारी देगी। {_team('govt_waiver')}",
        "partner_issue": f"जी, मैं समझ सकती हूँ। {_team('partner_issue')}",
        "audio_issue": f"माफ़ कीजिए जी, आपको बात करने में दिक्कत हो रही है। {_team('audio_issue')}",
        "new_number": "जी, अपना नया मोबाइल नंबर बता दीजिए।",
        "new_number_done": f"ठीक है जी, जाँच के लिए {_team('new_number_done')}",
        "part_payment": f"जी, आधी या कुछ रकम के बारे में मैं यहाँ तय नहीं कर सकती। {_team('part_payment')}",
        "stop_noted": "ठीक है जी, आपकी बात टीम तक पहुँचा दी है। आपको हुई परेशानी के लिए माफ़ी चाहती हूँ।",
        "team_followup": "ठीक है जी, हमारी टीम आपसे बात करेगी।",
    }


def _has(text: str, pattern: str) -> bool:
    return re.search(pattern, text) is not None


TEAM_LINES = ["हमारी कलेक्शंस टीम इसी पर आपसे बात करेगी।", "कलेक्शंस टीम का कोई साथी आपसे संपर्क करेगा।", "हमारी टीम आपको सही जानकारी देने के लिए बात करेगी।", "टीम इसे देखकर आपसे बात करेगी।"]
TEAM_CALL = TEAM_LINES[0]
def _team(key: str) -> str:
    return TEAM_LINES[sum(map(ord, key)) % len(TEAM_LINES)]
NEVER_TOOK = r"(koi )?loan (liya )?(hi )?(nahi|nahin|nai) (liya|hai)|loan liya hi (nahi|nahin|nai)|galat loan|fake loan"
MANY_CALLS = r"\b(\d+|do|teen|char|chaar|paanch|kai) baar (call|phone|fon)|baar baar (call|phone|fon)|(mera )?number band kar"
RESTRUCTURE = r"moratorium|restructur|re structur|(emi|kist)[^?]{0,15}(chhoti|choti|kam) kar|tenure badha"
AGENT_CASH = r"(recovery|agent|executive|ladke|ladka|aadmi)[^?]{0,40}(cash|paise|paisa|nakad)[^?]{0,60}(raseed|rasid|receipt)[^?]{0,15}(nahi|nahin|nai)"
NEW_BANK = r"(purana )?(bank|khata|account)[^?]{0,20}band ho|(nayi|naye|naya|new|dusr[ei]|doosr[ei]) (bank|account|khate|khata)[^?]{0,30}(emi|kist|katwa|katva|kat)"
PART_PAY = r"(sirf|abhi)[^?]{0,20}\b\d{3,}\b[^?]{0,40}(jama kar d|de d|bhar d)(u|oo)n?\b"
DATE_CHANGE = r"(emi|kist)[^?]{0,15}(date|tarikh|tareekh)[^?]{0,30}(badal|badha|change|kar d[eo])"
GOVT_WAIVER = r"(sarkar|government|govt)[^?]{0,50}(maaf|waive)"
PARTNER = r"(bhai|partner)[^?]{0,60}(hissa|share)[^?]{0,20}(nahi|nahin|nai)"
AUDIO = r"(aa?waa?z)[^?]{0,15}(kat|cut|toot)|(hindi)[^?]{0,15}(kam|nahi|nahin) (samajh|aati)"
NEW_NUMBER = r"(naya|new|dusra|doosra) (mobile )?(number|nambar)[^?]{0,30}(note|likh|le lo|save|call)"
OTHER_PERSON = r"\b(main|mai)\b[^?]{0,12}\b(unka|unki|uska|uski|inka|inki)\s+(bhai|beta|beti|papa|pati|patni|wife|dost)\b|guarantor|co ?applicant"
WRONG = r"wrong number|galat number|rong number|गलत नंबर|ग़लत नंबर"
STOP = r"(call|phone|fon|कॉल|फोन|फ़ोन)\s*(mat|na |nahi|मत|न )|mat karo call|band karo call|pareshan mat|परेशान मत"
DISPUTE = r"loan (hi )?(nahi|nahin) liya|maine koi loan|galat amount|amount galat|galat hai|fraud|fraad|लोन नहीं लिया|ग़लत है|गलत है"
BUSY = r"busy|vyast|baad m(e|ei)n? (call|phone|baat)|baad me|abhi baat nahi|gaadi chala|driving|meeting|व्यस्त|बाद में"
AWAY = r"\babhi (nahi|nahin) (hai|hain|hen)\b|(ghar|yahan|yaha)\s*(pe |par )?(nahi|nahin)|bahar (gaye|gaya|hai)|so rahe|available nahi|घर पर नहीं|बाहर गए|नहीं हैं"
DEBIT = r"(nahi|nahin)\s*(kat|kate|kata)\b|(kat|kate)\s*(nahi|nahin)|(kati|kata|katta|katti|debit|cut)\s*(hi )?(nahi|nahin)|(nahi|nahin)\s*(kati|kata|cut|debit)|auto ?debit|mandate|nach|कटी नहीं|नहीं कटी|नहीं कटा"
FUTURE = r"dung[aie]|doonga|denge|karung[aie]|karoong[aie]|karenge|kar dega|bharung[aie]|bhar d(u|oo)ng|de d(u|oo)ng|hojaega|ho jaega|ho jayega|करूँगा|करूंगा|दूँगा|दूंगा|देंगे|करेंगे|भर दूं|भर दूँ|हो जाएगा"
DATE = r"\bkal\b|\baaj\b|parso|tarik|taarik|tareekh|salary (aate|aane|ke baad)|hafte|week|mahine|month|somvaar|somwar|mangal|budh|guru|shukr|shanivar|ravivar|monday|tuesday|wednesday|thursday|friday|saturday|sunday|din (me|mein|baad)|january|february|march|april|may\b|june|july|august|september|october|november|december|\d+\s*(tak|ko|date)|कल|आज|परसों|तारीख|तारीख़|हफ्ते|महीने|नवंबर|दिसंबर"
PAID = r"\bmaine\s+(?:to\s+|toh\s+)?bhar\s*(?:ti|di|dii)\s+(?:thi|tha)\b|\bbharti\s+thi\b|\b(de|bhar|jama kar|pay kar)\s*chuk(a|i|e)\b|\bpehle hi (de|bhar|jama)\b|(phone ?pe|phonepe|google ?pay|gpay|paytm|upi|net ?banking|online|cash|cheque|branch|app)[^.?!]{0,25}(kiya tha|kar diya|kar di |kar chuk|de diya|de di |bhej diya|bhej di|kiya hai)|(jama|bhar|pay|paid|payment|kist|emi|installment)[^.?!]{0,25}(kar d[iy]|kar chuk|ho gay|ho chuk|di thi|diya tha|bhar di|chuka)|already|kar di hai|kar diya hai|bhar di|bhar diya|jama kar di|de diya|de di |paid|जमा कर दी|जमा कर दिया|भर दी|भर दिया|जमा हो गई|कर चुका"
# slow shop, unsold crop, idle vehicle: money trouble, unless a day to pay was said with it (then it is a promise)
EXCUSE = r"(dukaan|dukan|shop|kaam|business|dhandh\w*)[^?]{0,20}\b(thanda|thandha|manda|mandi)\b|\b(fasal|fasl)\b[^?]{0,20}\b(nahi|nahin|nai)\b|(gaadi|gadi|truck|tractor)[^?]{0,20}\b(garage|garaj|khadi|kharab)\b|\bbh?aa?da\b[^?]{0,20}\b(nahi|nahin|nai)\b"
HARD = r"business (band|thap|nahi chal)|dhandh\w* (band|thap|mand)|kaam (band|nahi chal)|haath tang|tangi\b|aarthik|financial (problem|issue|trouble)|nuksan|ghata\b|kamai (nahi|band)|income (nahi|band)|pais[ae]\s*(nahi|nahin|nai)|nahi hai pais|dikkat|problem|pareshani|naukri|job (chali|chhut)|bimaar|bimar|hospital|nuksaan|kaam band|tangi|पैसे नहीं|दिक्कत|परेशानी|बीमार|नौकरी"
PENALTY = r"penalty|penlty|charge|late fee|jurmana|byaj|byaaj|पेनल्टी|चार्ज|जुर्माना|ब्याज"
HOWPAY = r"kaise (jama|bhar|pay|de)|kahan (jama|bhar|pay|de)|kidhar jama|online|upi|phone ?pe|google ?pay|link bhej|कैसे जमा|कहाँ जमा|ऑनलाइन"
AMOUNT = r"kitn[ie]\s*(kist|emi|rupe|rupa|paise|amount|ki hai|hai)|kitna\s*(amount|paisa|rupaya|baaki|dena|bharna)|amount kya|kaun si kist|konsi kist|kab ki (kist|thi)|कितनी किस्त|कितना|कितने रुपये|कौन सी किस्त"
MACHINE = r"robot|machine|computer|recording|\bai\b|insaan|asli (aurat|ladki|aadmi)|real (person|human)|human|रोबोट|मशीन|इंसान|एआई"
RELATIVE = r"(uska|uski|unka|unki|inka|inke) (bhai|beta|beti|papa|pita|maa|mata|wife|pati|patni|dost|rishtedar)|(bhai|beta|beti|papa|wife|pati|patni|dost) (bol|hoon|hu |hun)|उनका|उनकी|का भाई|का बेटा|की पत्नी|के पापा"
CONFIRM = r"\bha+n?\b|haanji|hanji|\byes\b|\bhao\b|bol rah[aie] h(oo|u)n|hi bol|se (hi )?(ho rah[ie]|baat ho)|speaking|हाँ|हां|बोल रहा हूँ|बोल रही हूँ|से हो रही"
ABOUT = r"kya (kaam|baat)|kaam (tha|hai|kya)|kis (liye|kaam|baare|silsile)|ky(un|on)? (call|phone|fon)|(emi|kist|loan)[^.?]{0,20}(baare|bare|batai|bataiye|batao|detail|jaankari)|(batai|bataiye|batao)[^.?]{0,20}(emi|kist|loan)|क्या काम|किस लिए|क्यों कॉल|के बारे में"
WHO = r"(aap|tum)\s*kaun|kaun (bol|baat)|kahan se|kis (company|kaam|liye|baare)|kyun? (call|phone)|kya kaam|robot|machine|ai ho|आप कौन|कौन बोल|कहाँ से|किस लिए|क्यों कॉल"
UNSURE = r"samajh (nahi|nahin)|sunai nahi|dobara|phir se bol|repeat|kya bola|समझ नहीं|दोबारा|फिर से"
# the questions of the owner-approved lines C1-C6
TODAY = r"\baaj\b|subah|आज|सुबह"
PUT_IN = r"daal|\bdal(a|e|i|ya|wa|va|aa|va)|dalv|dalw|jama|deposit|डाल|जमा"
CUT = r"\bkat|\bcut|bounce|कट|बाउंस"
WILL_I = r"dung[aie]|doonga|karung[aie]|karoong[aie]|d(aa|a)lung|दूँगा|दूंगा|करूँगा|करूंगा|डालूँगा|डालूंगा"
WAIVE = r"maaf|\bmaf\b|hata|waive|kam kar|kam ki|mat lag|na lagao|nahi lagao|माफ़|माफ|हटा|कम कर|कम की|मत लगा"
NO_LOAN_NO = r"(loan|लोन)\s*(account\s*|अकाउंट\s*)?(number|नंबर)[^?]{0,25}(nahi|nahin|bhool|नहीं|भूल)|(nahi|nahin|नहीं)[^?]{0,15}(loan|लोन)\s*(number|नंबर)"
BRANCH = r"branch|\bcash\b|naqad|nakad|ब्रांच|कैश|नकद"
MAY_I = r"sakt|sakat|chalega|lete h|loge|\b(du|doon|dun|karu|karoon)\b|सकत|चलेगा|(दूँ|दूं|करूँ|करूं)(?=\s|\?)"
NOC = r"\bnoc\b|\bn o c\b|एनओसी|एन ओ सी"
PAPERS = r"kagaz|kaagaz|kagaj|\bpapers?\b|document|कागज़|कागज|पेपर"
NOT_GOT = r"(nahi|nahin) (mil|aa)|kab (mil|aa)|vaapas|wapas|waapas|नहीं मिल|कब मिल|वापस|नहीं आ"
# a customer who has just confirmed and carries on talking (see keeps_confirmation)
NOT_ME = r"\b(main|mai)\b[^?]{0,20}\b(nahi|nahin|nai)\s*(hoon|hu\b|hun|bol)|(मैं)[^?]{0,20}नहीं\s*(हूँ|हूं|बोल)"
ACK_WORDS = set("haan han ha haanji hanji ji jee yes hao main mai me hi bol raha rahi rha rhi hoon hu hun boliye bolo bataiye batao hello accha achha acha theek thik ok okay se ho speaking sir madam "
                "हाँ हां जी मैं ही बोल रहा रही हूँ हूं बोलिए बताइए हेलो अच्छा ठीक है से हो hai".split())
NO_ONLY = {"nahi", "nahin", "nahee", "nai", "no", "naa", "na", "नहीं", "ना"}
IDENTITY = r"bol rah[aie]|bol rha|bol rhi|speaking|hi h(oo|u)n|बोल रहा|बोल रही"
YES_W = r"\b(haan?|han|haanji|hanji|ji|yes|bilkul|sahi|bol raha|bol rahi|boliye|bolo|speaking|hao)\b|हाँ|हां|जी|बोलिए|बोल रहा|बोल रही"
NO_W = r"\b(nahi|nahin|nahee|nai|no|naa|koni)\b|नहीं|ना\b"


# ------------------------------------------------------------------ what the customer said about WHEN
# "agle mahine" is not a date: she repeats what was said, and says "your date" only when a day was named (owner, 2026-12-01).
_REMIND = "ध्यान रखिए, किस्त ज़रूर जमा होनी चाहिए।"

# ------------------------------------------------------------------ owner-approved collection answers A1-A5, B1-B15 and C1-C4 (2026-12-02)
_QUESTION_WORDS = r"\?|\b(kya|kaise|kab|kitn[aei]|kyun|kyu|kyon|kaun|kahan|kaha|kis|kisko|sakta|sakte|sakti|milega|milegi|hoga|hogi|lagega|lagegi|chahiye|batao|bataiye)\b"
CALL_HOURS = (r"(subah|savere|raat|rat|shaam|sham|dopahar)[^?]{0,25}\b(kyun|kyu|kyon)\b[^?]{0,15}(call|phone|fon)|\b(kyun|kyu|kyon)\b[^?]{0,15}(subah|savere|raat|shaam|sham)[^?]{0,15}(call|phone)"
              r"|kis (time|samay|waqt|baje)[^?]{0,10}(call|phone)|(call|phone)[^?]{0,15}(kis|kitne) (time|samay|baje)|(raat|rat|subah|savere|shaam|sham|dopahar)\s*(ko|me|mein|mai)?\s*(call|phone|fon)\s*(mat|na |nahi)"
              r"|(call|phone)[^?]{0,12}(raat|subah|savere)[^?]{0,10}(mat|nahi)")
FAMILY_CALLS = (r"(ghar\s*wal\w*|parivar|family|papa|pita|maa|mummy|bhai|beti|beta|wife|patni|pati|padosi|office wal\w*|boss|rishtedar)\s*(ko|se)?[^?]{0,20}(call|phone|fon)"
                r"|(mere|meri)\s*(ghar wal\w*|papa|bhai|wife|office|boss)[^?]{0,15}(call|phone)|\b(kyun|kyu|kyon)\b[^?]{0,20}(ghar wal\w*|papa|office|boss|rishtedar)")
THREAT = r"dhamki|dhamka|threat|badtameez|bad ?tameez|gaali|\bgali\b|abuse|insult|bezzati|beizzat|pareshan\s*kar|harass|zabardasti|jabardasti|धमकी|बदतमीज़|बदतमीज"
HOME_VISIT = (r"ghar\s*(par|pe|per)?\s*(aadmi|admi|banda|log|agent|recovery|vasooli|vasuli|bhej|aayeng\w*|aaoge|aaenge)|(aadmi|admi|recovery|vasooli|vasuli|log|agent)[^?]{0,15}(ghar|bhej|aayeng|aaoge)"
              r"|ghar (aa|pahunch)|vasooli|vasuli")
COMPLAINT = (r"(rbi|ombudsman|consumer court|police|thana|sachet|complaint|shikayat|shikaayat|grievance)[^?]{0,25}(karunga|karungi|karenge|karoonga|kar dunga|dalunga|likhunga|jaunga|jaungi)"
             r"|(karunga|karungi|karenge|kar dunga)[^?]{0,20}(rbi|complaint|shikayat|police|ombudsman)|complaint (karni|karna|karo|darj)|shikayat (karni|karna|karo|darj)|\brbi (me|mein|ko)\b|ombudsman")
EMI_DATE = (r"(emi|kist|kisht|installment)[^?]{0,15}(date|tarikh|tareekh|taarikh)[^?]{0,20}\b(kya|kab|konsi|kaun)\b|(har|every)\s*(mahine|month)[^?]{0,20}(date|tarikh|kab)"
            r"|(date|tarikh|tareekh)\s*(kya|kab)\s*(hai|hoti|rehti)")
BOUNCE_WHY = (r"(bounce|return|fail|reject|dishonou?r)\w*[^?]{0,20}\b(kyun|kyu|kyon|kaise|reason|wajah|vajah|karan)\b|\b(kyun|kyu|kyon|kaise)\b[^?]{0,20}(bounce|return|fail|reject)"
              r"|(wajah|vajah|reason|karan)[^?]{0,15}(bounce|return|fail)")
MANDATE = r"(mandate|nach|ecs|auto ?debit|autodebit)[^?]{0,25}(badal|change|naya|new|update|dusra|doosra|cancel)|bank account (badal|change|band ho)|account (badal|change) (gaya|gaye|liya|diya|kar)"
DEBITED_MISSING = (r"(paise|paisa|amount|rakam)[^?]{0,20}(kat|cut|debit|nikal)\w*[^?]{0,30}(jama|credit|update|dikh|show|nahi)|(kat|cut)\s*(gay[ae]|gaya|chuk\w*|ho gay\w*)[^?]{0,40}(jama|dikh|update|show|nahi)"
                   r"|(jama|update)\s*(nahi|nahin)\s*(dikh|ho)\w*[^?]{0,20}(kat|bank)|bank (se|me|mein)[^?]{0,20}(kat|cut|nikal)\w*")
ACCOUNT_INFO = (r"(kitn[ie]|kitna|kaun ?si|kab tak)[^?]{0,15}(kist|kisht|emi|installment)[^?]{0,15}(baaki|bachi|bacha|rehti|reh gayi|dena|bharni|bhar chuka)"
                r"|(kist|kisht|emi|installment)[^?]{0,15}(kitn[ie]|kitna|kab tak)[^?]{0,10}(baaki|bachi|rehti|dena|bharni)|total[^?]{0,20}(dena|bharna|baaki|amount)|(kul|poora|pura|sab)[^?]{0,10}(kitna|amount|baaki|dena)"
                r"|statement|loan kab (khatam|puri|complete)|(balance|baaki)[^?]{0,10}(kitna|kya)|outstanding")
RECEIPT_CHEQUE = r"receipt|rasid|raseed|rasis|चेक|cheque|check se|\bdd\b|demand draft"
BRANCH_CONTACT = (r"branch[^?]{0,15}(kahan|kidhar|kaha|address|pata|kis)|(kahan|kidhar|kaha)[^?]{0,15}branch|nazdik\w*[^?]{0,10}branch|(officer|adhikari|manager|senior|supervisor)[^?]{0,25}(number|baat|contact|se baat)"
                  r"|(number|contact)[^?]{0,30}(officer|manager|senior)")
EXTENSION = (r"(kuch|thoda|thodi|kuchh)\s*(din|time|samay|waqt|mohlat)|mohlat|time (de|mil|badha|chahiye)|extension|\baadhi\b|\badhi\b|\bhalf\b|thodi thodi|kisto mein|part payment|partial"
             r"|date (badal|change|aage|badhao|badhana)|(badal|change|aage)[^?]{0,10}(date|tarikh)|settlement|kam paise|samjhauta|one ?time settle|waive off")
CREDIT_IMPACT = r"cibil|civil score|credit (score|report)|bureau|score (kharab|girega|girta)|report (hogi|karoge|karenge|jayegi)|defaulter|blacklist|black list"
LEGAL = (r"legal|notice|\bcourt\b|case (kar|daal|file)|vakil|lawyer|advocate|\bfir\b|jail|arrest|gaadi\s*(utha|le jaa|jab|kheench|khinch)|vehicle\s*(utha|seize|le jaa)|utha\s*(loge|lenge|le jaa)|seize|repossess"
         r"|nilaam|auction|(property|ghar|makaan|dukaan)[^?]{0,15}(utha|seize|nilaam|le loge|kurk)|kurk")
FORECLOSE = (r"foreclos|pre ?close|preclos|loan band karna|(poora|pura) (loan )?(chuk|band|bhar)|loan (band|close|khatam) kar\w*|early (closure|payment)|jaldi (band|chuka)|band karna hai")
RC_PAPERS = r"\brc\b|r\.c\.|original (papers|documents|kagaz|file)|asli (kagaz|papers)|(gaadi|vehicle|property|makaan)[^?]{0,10}(papers|kagaz|document|rc)|rc book|sale deed|title deed"
EMERGENCY = r"emergency|medical|hospital|bimar|bimaar|accident|operation|\bdeath\b|mrityu|nidhan|antim sanskar"
OTHER_LOAN = r"(dusra|doosra|naya|new|ek aur)\s*loan|top ?up|loan (chahiye|lena|mil sakta)"
RECORDING = r"call record|recording|record ho"
CHARGE_WHY = r"(charge|penalty|fee|jurmana|late fee)[^?]{0,25}\b(kis|kyun|kyu|kyon|kaise|kaisa)\b|\b(kis|kyun|kyu|kyon)\b[^?]{0,12}(liye|karan|wajah|vajah)[^?]{0,15}(charge|penalty|fee|jurmana)"


def _bank(reply_id: str, fallback: str) -> str:
    """The owner-approved bank reply with this id (knowledge/reply_bank.json), so the wording lives in one place."""
    try:
        import replybank
        return replybank.entry(reply_id)["reply"]
    except Exception:
        return fallback
WHEN_WORDS = {"today": "आज", "tomorrow": "कल", "day_after": "परसों", "this_week": "इसी हफ्ते", "next_week": "अगले हफ्ते", "this_month": "इसी महीने",
              "month_end": "महीने के आख़िर में", "next_month": "अगले महीने", "few_days": "कुछ दिनों में", "salary": "सैलरी आने के बाद",
              "monday": "सोमवार को", "tuesday": "मंगलवार को", "wednesday": "बुधवार को", "thursday": "गुरुवार को", "friday": "शुक्रवार को",
              "saturday": "शनिवार को", "sunday": "रविवार को"}
_NEXT = r"(?:agl[aei]|agale|next|aane\s*wal[aei]|अगले|अगला|अगली)"
_THIS = r"(?:is|isi|iss|issi|this|इस|इसी)"
_MONTH = r"(?:mahin\w*|maheen\w*|month|महीन\w*)"
_WEEK = r"(?:haft\w*|week|हफ्त\w*|सप्ताह)"
_WHEN_PATTERNS = (
    ("month_end", _MONTH + r".{0,14}(?:end|aakhir|akhir|aakhri|आख़िर|आखिर)|(?:end|aakhir|akhir)\s+(?:of\s+)?(?:the\s+)?" + _MONTH),
    ("next_month", _NEXT + r"\s+" + _MONTH),
    ("next_week", _NEXT + r"\s+" + _WEEK),
    ("this_month", _THIS + r"\s+" + _MONTH),
    ("this_week", _THIS + r"\s+" + _WEEK),
    ("salary", r"(?:salary|pagaa?r|tankhw?a\w*|सैलरी|तनख्वाह).{0,20}(?:baad|bad\b|aate|aane|aayegi|aaegi|milte|milne|बाद|आते|आने)"),
    ("few_days", r"\bdin(?:on)?\s+(?:mein|me|m|baad|bad|ke\s+andar)\b|\bdays?\b|दिन\s*(?:में|बाद)"),
    ("monday", r"somvaa?r|somwar|monday|सोमवार"), ("tuesday", r"mangal\s*v?w?aa?r|mangal\b|tuesday|मंगलवार"),
    ("wednesday", r"budh\s*v?w?aa?r|budh\b|wednesday|बुधवार"), ("thursday", r"guru\s*v?w?aa?r|\bguru\b|brihaspati|thursday|गुरुवार"),
    ("friday", r"shukr\w*|friday|शुक्रवार"), ("saturday", r"shaniv\w*|shaniwar|saturday|शनिवार"), ("sunday", r"ravivaa?r|itvaa?r|itwar|sunday|रविवार"),
    ("day_after", r"\bpars[oa]n?\b|day\s+after|परसों"), ("tomorrow", r"\bkal\b|tomorrow|कल"), ("today", r"\baaj\b|\btoday\b|आज"),
)
_NUMBER = (r"(?:\d{1,2}|ek|pehli|pahli|do|doosri|dusri|teen|teesri|tisri|chaar|char|chauthi|paanch|panch|paanchvi|chhe|chhah|saat|aath|nau|das|dus|gyarah|barah|baarah|terah|chaudah|pandrah|"
           r"solah|satrah|atharah|unnis|bees|ikkees|ikkis|baees|bais|teis|teees|chaubees|pachees|pachis|chhabbees|sattaees|attaees|untees|tees|ikattees|first|second|third|fifth|tenth|fifteenth|twentieth|"
           r"एक|दो|तीन|चार|पाँच|पांच|छह|सात|आठ|नौ|दस|पंद्रह|बीस|पच्चीस|तीस)")
_MONTH_NAME = r"(?:january|february|march|april|may|june|july|august|september|october|november|december|janvari|farvari|march|aprail|agast|sitambar|aktubar|navambar|disambar|जनवरी|फरवरी|मार्च|अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर)"
_A_DATE = (r"(?<!\w)" + _NUMBER + r"(?:\s*(?:st|nd|rd|th|वीं))?\s*(?:tarik\w*|taarik\w*|tareekh|tarekh|tarkh|date|तारीख\w*|तारीख़)",
           r"(?:tarik\w*|taarik\w*|tareekh|date|तारीख़?)\s+" + _NUMBER + r"(?!\w)",
           r"(?<!\w)" + _NUMBER + r"(?:\s*(?:st|nd|rd|th))?\s+" + _MONTH_NAME, _MONTH_NAME + r"\s+(?:ki\s+|की\s+)?" + _NUMBER + r"(?:\s*(?:st|nd|rd|th))?(?!\w)",
           r"(?<!\w)\d{1,2}(?:\s*(?:st|nd|rd|th))?\s+(?:ko|tak|को|तक)(?!\w)", r"^\W*" + _NUMBER + r"(?:\s+(?:ko|tak))?\W*$")
_NO_DATE_YET = r"(?:tarik\w*|taarik\w*|tareekh|date|तारीख़?)\s+(?:\w+\s+){0,3}?(?:nahi|nahin|nai|नहीं)\s+(?:bata|pata|de\b|bol|बता|पता)|pata\s+(?:nahi|nahin)\s+kab|kab\s+(?:\w+\s+){0,3}?pata\s+(?:nahi|nahin)"


def said_when(t: str) -> str:
    """"date" when a day of the month was named, else a key of WHEN_WORDS, else "" (time spoken of, but nothing she can repeat)."""
    if any(re.search(p, t.strip()) for p in _A_DATE):
        return "date"
    return next((key for key, pattern in _WHEN_PATTERNS if re.search(pattern, t)), "")


def promise_key(t: str) -> str:
    when = said_when(t)
    if when == "date":
        return "promise_noted"
    return f"promise_{when}" if when else "promise_plain"


class CollectionCall:
    """Has the same face as brain.Call, so the server drives it the same way."""
    collection = True

    def __init__(self, c: dict):
        self.customer = c
        self.say = lines(c)
        self.stage = "identity"
        self.finished = False
        self.more_coming = False
        self.flow = None                       # no loan-enquiry form in a collection call
        self.form, self.flags, self.confirmed, self.audit = {}, {}, set(), []
        self.outcome = "incomplete"
        self.notes = []                        # what the customer said that matters (dates, reasons)
        self.unclear = 0
        self.introduced = False                 # she has already said again who she is

    # --- the face the server uses
    def opening(self) -> str:
        return self.say["opening"]

    def start_with(self, text: str) -> None:
        pass

    def not_heard(self) -> str:
        return "माफ़ कीजिए, आपकी आवाज़ साफ़ नहीं आई। कृपया दोहराइए।"

    def reply(self, user_text: str) -> str:
        t = " " + re.sub(r"[^\w\sऀ-ॿ?]", " ", user_text.lower()) + " "
        return getattr(self, "_" + self.stage)(t, user_text.strip())

    # --- helpers
    def _end(self, key: str, outcome: str, note: str = "") -> str:
        self.finished, self.stage, self.outcome = True, "done", outcome
        if note:
            self.notes.append(note)
        return self.say[key]

    def _go(self, stage: str, key: str, note: str = "") -> str:
        self.stage, self.unclear = stage, 0
        if note:
            self.notes.append(note)
        return self.say[key]

    def _again(self, key: str) -> str:
        self.unclear += 1
        if self.unclear >= 4:                              # four times in a row without an answer: the team takes over
            return self._end("team_followup", "team_followup")
        return self.say[key]

    def _always(self, t: str, raw: str):
        """Things that matter at any point of the call."""
        if self.stage != "identity" and _has(t, OTHER_PERSON):          # not the borrower after all: no more is said about the loan
            return self._end("wrong_person", "wrong_person", raw)
        if self.stage != "identity":
            if _has(t, NEVER_TOOK):
                return self._end("dispute_noted", "dispute", raw)
            if _has(t, AGENT_CASH):
                return self._go("agent_detail", "agent_ask", raw)
            if _has(t, MANY_CALLS):
                return self._end("calls_complaint", "stop_calling", raw)
            if _has(t, RESTRUCTURE):
                return self._end("restructure", "team_followup", raw)
            if _has(t, NEW_BANK):
                return self._end("new_mandate", "team_followup", raw)
            if _has(t, DATE_CHANGE):                       # asking to move the due date is not a promise to pay
                return self._end("date_change", "team_followup", raw)
            if _has(t, GOVT_WAIVER):                       # "sarkar ne maaf kar diya" is not "I have paid"
                return self._end("govt_waiver", "dispute", raw)
            if _has(t, PARTNER):
                return self._end("partner_issue", "team_followup", raw)
            if _has(t, AUDIO):
                return self._end("audio_issue", "team_followup", raw)
            if _has(t, NEW_NUMBER):
                return self._go("new_number", "new_number", raw)
            if _has(t, PART_PAY):
                return self._end("part_payment", "team_followup", raw)
        if _has(t, CALL_HOURS):
            return self._go("callback", "call_hours", raw)
        if _has(t, STOP):
            return self._end("stop_noted", "stop_calling", raw)
        if _has(t, BUSY) and not _has(t, EXTENSION):
            return self._go("callback", "ask_callback", raw)
        return None

    # --- stages
    def _new_number(self, t, raw):
        return self._end("new_number_done", "team_followup", "new number said: " + raw)

    def _agent_detail(self, t, raw):
        return self._end("agent_done", "complaint", raw)

    def _identity(self, t, raw):
        name = self.customer["name_en"].lower()
        if _has(t, WRONG):
            return self._end("wrong_person", "wrong_person")
        hit = self._always(t, raw)
        if hit:
            return hit
        if _has(t, AWAY) or _has(t, RELATIVE):              # someone else of the family: nothing about the loan
            return self._go("other_time", "ask_when_available")
        if _has(t, MACHINE):
            return self._again("robot")                      # a sincere question: never claim to be a person
        named = name in t or self.customer["name"] in t
        asked_who = _has(t, WHO)
        if not _has(t, NO_W):
            # "haan, mohan ji se ho rahi hai, aap kaun?" confirms AND asks: confirm first, and move on to the reason of the call.
            # With a "who are you?" in it, a bare "ji" or "boliye" is not enough - it must be a clear yes or the name.
            confirmed = _has(t, CONFIRM) or named or (not asked_who and _has(t, YES_W))
            if confirmed:
                return self._go("emi", "emi_info")
        if asked_who or _has(t, ABOUT):
            self.unclear += 1                                # she introduces herself once; after that only the short question
            if self.unclear >= 4:
                return self._end("team_followup", "team_followup")
            if asked_who and not self.introduced:
                self.introduced = True
                return self.say["who_before"]
            return self.say["confirm_again"]
        if _has(t, NO_W):
            return self._end("wrong_person", "wrong_person")
        return self._again("confirm_again")

    def _other_time(self, t, raw):
        return self._end("available_noted", "not_available", raw)

    def _callback(self, t, raw):
        return self._end("callback_noted", "callback", raw)

    def _approved(self, t, raw):
        """The questions answered with the owner-approved lines C1, C2, C4, C5 and C6 (C3, the plain charge question, is in _question)."""
        if _has(t, FUTURE) and _has(t, DATE) and not _has(t, CUT):
            return None                                       # "kal jama kar dunga" is a promise, whatever else was said
        if _has(t, NO_LOAN_NO):
            return self._go("loan_id", "no_loan_number", raw)
        if _has(t, TODAY) and _has(t, PUT_IN) and _has(t, CUT) and not _has(t, WILL_I):
            return self._go("date", "deposited_today", raw)
        if _has(t, PENALTY) and _has(t, WAIVE):
            return self._go("date", "penalty_waiver", raw)
        if _has(t, NOC) or (_has(t, PAPERS) and _has(t, NOT_GOT)):
            return self._go("date", "noc_pending", raw)
        if _has(t, r"\b(ladke|ladka|aadmi|admi|agent|executive)\b[^?]{0,15}\b(cash|nakad|naqad|paise|paisa)\b"):          # cash to a person: receipt first
            return self._go("date", "pay_branch", raw)
        if _has(t, BRANCH) and _has(t, MAY_I) and not _has(t, FUTURE):
            return self._go("date", "pay_branch", raw)
        return None

    def _topics(self, t, raw):
        """A1-A5, B1-B15: what the customer asks about conduct, the account and the payment. None = not one of these."""
        if _has(t, THREAT):
            return self._end("harassment", "complaint", raw)                 # never a push for a payment date
        if _has(t, COMPLAINT):
            return self._end("complaint_escalation", "complaint", raw)
        if _has(t, FUTURE) and _has(t, DATE) and not _has(t, CUT):
            return None                                                       # "kal jama kar dunga" is a promise, whatever else was said
        if _has(t, CHARGE_WHY):
            return self._go("date", "penalty", raw)
        if _has(t, FAMILY_CALLS):
            return self._go("date", "family_calls", raw)
        if _has(t, HOME_VISIT):
            return self._go("date", "home_visit", raw)
        if _has(t, LEGAL):
            return self._go("date", "legal_unsure", raw)
        if _has(t, EMI_DATE):
            return self._go("date", "emi_due", raw)
        if _has(t, DEBITED_MISSING) and not _has(t, DEBIT):          # "paise nahi kate" is the opposite: not debited
            return self._end("debited_missing", "debit_issue", raw)
        if _has(t, BOUNCE_WHY):
            return self._go("debit_date", "bounce_why", raw)
        if _has(t, MANDATE):
            return self._go("date", "mandate_change", raw)
        if _has(t, FORECLOSE):
            return self._go("callback", "foreclosure", raw)
        if _has(t, RC_PAPERS):
            return self._go("date", "rc_papers", raw)
        if _has(t, CREDIT_IMPACT):
            return self._go("date", "credit_impact", raw)
        if _has(t, EXTENSION):
            return self._go("callback", "extension", raw)
        if _has(t, EMERGENCY):
            return self._go("callback", "emergency", raw)
        if _has(t, ACCOUNT_INFO):
            return self._go("date", "account_info", raw)
        if _has(t, RECEIPT_CHEQUE):
            return self._go("date", "receipt_cheque", raw)
        if _has(t, BRANCH_CONTACT):
            return self._go("date", "branch_contact", raw)
        if _has(t, OTHER_LOAN):
            return self._end("other_loan", "team_followup", raw)
        if _has(t, RECORDING):
            return self._go("date", "other_question", raw)
        return None

    def keeps_confirmation(self, text: str) -> bool:
        """The customer said yes, Ria began the next line, and they carried on with `text`. True: they stay confirmed and `text` is
        answered on its own. False: both are judged together at the identity step again - for anything that may mean this is not
        the customer, and for a mere second "yes" or "who are you?", after which Ria says her line again."""
        t = " " + re.sub(r"[^\w\sऀ-ॿ?]", " ", text.lower()) + " "
        names = (self.customer["name_en"].lower(), self.customer["name"])
        if any(_has(t, p) for p in (WRONG, AWAY, RELATIVE, NOT_ME)):
            return False
        if any(_has(t, re.escape(n) + r"\s*(ji\s*|जी\s*)?(nahi|nahin|नहीं)") for n in names):
            return False
        if _has(t, WHO) or _has(t, ABOUT) or _has(t, MACHINE):
            return False
        left = [w for w in t.replace("?", " ").split() if w not in ACK_WORDS and w not in names]
        return bool(left) and not set(left) <= NO_ONLY

    def _loan_id(self, t, raw):
        """After C4: whatever they say (name, mobile number) is noted for the team; then the date is asked."""
        hit = self._always(t, raw)
        if hit:
            return hit
        if _has(t, DISPUTE):
            return self._end("dispute_noted", "dispute", raw)
        if _has(t, FUTURE) and _has(t, DATE):
            return self._end(promise_key(t), "promise_to_pay", raw)
        return self._go("date", "after_details", raw)

    def _question(self, t, raw):
        if _has(t, PENALTY):
            return self._go("date", "penalty", raw)
        if _has(t, HOWPAY):
            return self._go("date", "how_pay", raw)
        if _has(t, AMOUNT) or _has(t, UNSURE) or _has(t, WHO):
            return self._again("emi_repeat")
        return None

    def _emi(self, t, raw):
        if _has(t, WRONG):
            return self._end("wrong_person", "wrong_person")
        hit = self._always(t, raw)
        if hit:
            return hit
        if _has(t, DISPUTE):
            return self._end("dispute_noted", "dispute", raw)
        answer = self._approved(t, raw) or self._topics(t, raw)
        if answer:
            return answer
        if _has(t, DEBIT):
            return self._go("debit_date", "debit_ask", raw)
        if _has(t, HARD) or (_has(t, EXCUSE) and not (_has(t, FUTURE) and _has(t, DATE))):
            return self._go("hard_date", "hardship_ask", raw)
        if _has(t, FUTURE):
            if _has(t, DATE) or said_when(t):
                return self._end(promise_key(t), "promise_to_pay", raw)
            return self._go("date", "ask_date", raw)
        if _has(t, PAID) and not _has(t, NO_W):
            return self._go("paid_detail", "ask_paid_detail", raw)
        if _has(t, MACHINE):
            return self._again("robot_after")
        if _has(t, ABOUT) and not _has(t, PENALTY) and not _has(t, HOWPAY):
            return self._again("emi_repeat")                # "bataiye, kya kaam tha / EMI ke baare mein bataiye"
        if _has(t, WHO):
            return self._again("who_after")
        question = self._question(t, raw)
        if question:
            return question
        if _has(t, NO_W):
            return self._go("date", "ask_date", raw)
        if _has(t, DATE) or said_when(t):
            return self._end(promise_key(t), "promise_to_pay", raw)
        if _has(t, IDENTITY) or self.customer["name"] in t or self.customer["name_en"].lower() in t:
            return self._again("emi_repeat")                # "haan, main hi bol raha hoon" says who is speaking, not that it is paid
        if _has(t, YES_W):                                  # "haan" to "have you paid?"
            return self._go("paid_detail", "ask_paid_detail", raw)
        if len(t.split()) >= 3 and _has(t, _QUESTION_WORDS):
            return self._go("date", "other_question", raw)   # a question she has no answer for: the team will tell, and she asks for the date
        return self._again("ask_paid_again")

    def _paid_detail(self, t, raw):
        hit = self._always(t, raw)
        return hit or self._end("paid_noted", "paid_claimed", raw)

    def _date(self, t, raw, no_date_key="team_followup", no_date_outcome="team_followup"):
        hit = self._always(t, raw)
        if hit:
            return hit
        if _has(t, DISPUTE):
            return self._end("dispute_noted", "dispute", raw)
        answer = self._approved(t, raw) or self._topics(t, raw)
        if answer:
            return answer
        if _has(t, PAID) and not _has(t, NO_W) and not _has(t, FUTURE):
            return self._go("paid_detail", "ask_paid_detail", raw)
        if (_has(t, DATE) or said_when(t) or re.search(r"\d", t)) and not (_has(t, _NO_DATE_YET) and said_when(t) != "date"):
            return self._end(promise_key(t), "promise_to_pay", raw)
        if _has(t, HARD) and self.stage != "hard_date":
            return self._go("hard_date", "hardship_ask", raw)
        question = self._question(t, raw)
        if question:
            return question
        if len(t.split()) >= 3 and _has(t, _QUESTION_WORDS) and not _has(t, FUTURE) and not _has(t, _NO_DATE_YET):      # "tarikh abhi nahi bata sakta" is not a question
            return self.say["other_question"]
        self.unclear += 1
        if self.unclear >= 2:
            return self._end(no_date_key, no_date_outcome, raw)
        self.notes.append(raw)
        return self.say["ask_date_again"]

    def _hard_date(self, t, raw):
        if _has(t, NO_W) or _has(t, HARD):
            if not _has(t, DATE):
                return self._end("hardship_noted", "hardship", raw)
        return self._date(t, raw, "hardship_noted", "hardship")

    def _debit_date(self, t, raw):
        answer = self._approved(t, raw)
        if answer:
            return answer
        if (_has(t, DATE) or said_when(t) or re.search(r"\d", t)) and not (_has(t, _NO_DATE_YET) and said_when(t) != "date"):
            return self._end(promise_key(t), "debit_issue", raw)
        return self._date(t, raw, "team_followup", "debit_issue")

    def _done(self, t, raw):
        return self.say["team_followup"]


def save_result(call: CollectionCall, transcript: list, call_id: str, started: float) -> None:
    """One row per call in demo_crm/results.json (saved again as the call goes on)."""
    row = {"call_id": call_id, "customer_id": call.customer["id"], "started_at": datetime.fromtimestamp(started).strftime("%Y-%m-%d %H:%M:%S"),
           "outcome": call.outcome, "outcome_text": OUTCOMES.get(call.outcome, call.outcome), "customer_said": call.notes,
           "transcript": [{"who": "Ria" if r == "agent" else "Customer", "text": x} for r, x in transcript]}
    with _LOCK:
        rows = [r for r in results() if r["call_id"] != call_id] + [row]
        with open(RESULTS_FILE + ".writing", "w", encoding="utf-8") as f:
            json.dump(rows[-200:], f, ensure_ascii=False, indent=1)
        os.replace(RESULTS_FILE + ".writing", RESULTS_FILE)


def all_lines() -> list:
    """Every sentence of every demo customer, so the voice can prepare them before the first call."""
    out = []
    for c in customers():
        say = lines(c)
        out += [say[k] for k in ("opening", "emi_info")]
    for c in customers():
        out += list(lines(c).values())
    return list(dict.fromkeys(out))
