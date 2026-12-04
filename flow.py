"""Guided call flow for new-loan enquiries: the part that makes Ria behave like a proper finance calling agent.

A small language model is good at wording but unreliable at bookkeeping (it forgets what it was told, skips tools, invents digits).
So the bookkeeping is done here, in code, every turn:

  1. Pull the caller's exact values out of what they said (name, loan type, amount, job, income, city, existing loans,
     mobile number, consent, callback time). Numbers are parsed by code, never guessed by the model.
  2. If the caller asked something (interest, documents, how long ...), answer it with the approved reply from the reply bank.
  3. Ask the NEXT missing question, one at a time, acknowledging what was just captured.

Anything that is not a new-loan enquiry (existing customer, complaint, collections, odd requests) returns None, and brain.py
uses the full assistant (language model + CRM tools) for that turn. Switch the flow off with FLOW=0.

Test without voice:  python flow.py
"""
import random
import re

import db
import branches
import intents
import ask
import edits
import eligibility
import cibil
import forms
import replybank
import learner
import voice

FREE_RULES = ("तुम रिया हो, लक्ष्मी इंडिया फाइनेंस लिमिटेड की फ़ोन असिस्टेंट (महिला; कंपनी की ऑटोमेटेड असिस्टेंट - 'एआई' शब्द कभी मत बोलो, अपना परिचय सिर्फ़ पूछने पर दो, और इंसान होने का दावा कभी मत करो)। कॉलर ने अभी जो पूछा या कहा है उसका सीधा, सही और विनम्र जवाब दो।\n"
              "- हिंग्लिश में बोलो: आसान रोज़ की हिंदी देवनागरी में, लोन, ईएमआई, सैलरी, सिबिल जैसे अंग्रेज़ी शब्द भी देवनागरी में लिखो। अगर कॉलर पूरी अंग्रेज़ी में बोले तो अंग्रेज़ी में जवाब दो।\n"
              "- जवाब सिर्फ़ 1 से 2 छोटे वाक्यों का हो। कोई मार्कडाउन, लिस्ट या इमोजी नहीं। अपने लिए स्त्रीलिंग (करती हूँ, बताती हूँ) और कॉलर के लिए लिंग-निरपेक्ष शब्द, नाम के बाद 'जी'।\n"
              "- कंपनी, लोन के नियम, दस्तावेज़, चार्ज, सिबिल, ईएमआई वगैरह के बारे में सिर्फ़ नीचे लिखे तथ्यों और सामान्य, सरल समझाइश से जवाब दो। जो तथ्यों में नहीं है, उसके लिए साफ़ कहो कि टीम कन्फ़र्म करेगी। कोई नंबर, रेट, फ़ीस या तारीख़ अपनी तरफ़ से मत बनाओ।\n"
              "- लोन पास होने, रेट, लिमिट या समय का कोई वादा मत करो। ओटीपी, पिन, पासवर्ड कभी मत माँगो।\n"
              "- 'कैसे हो', 'धन्यवाद', 'कुछ और बात करनी है' जैसी बातों का छोटा, गर्मजोशी वाला जवाब दो और कहो कि वे बताएँ।\n"
              "- कॉलर से कोई नई जानकारी (नाम, नंबर, राशि) मत माँगो; वह फ़ॉर्म में अलग से पूछी जाती है।\n"
              "- अगर सवाल फ़ाइनेंस या बैंकिंग का है और जवाब नीचे के तथ्यों या सामान्य जानकारी में है, तो पूरा, साफ़ और सरल जवाब दो। अगर पक्का नहीं पता, तो ईमानदारी से कहो: इसके बारे में मुझे अभी पक्का नहीं पता, मैं इसे टीम से कन्फ़र्म करवा दूँगी। अंदाज़ा कभी मत लगाओ।\n"
              "- अगर सवाल फ़ाइनेंस या बैंकिंग से बिल्कुल अलग है (मौसम, क्रिकेट, राजनीति, धर्म, फ़िल्म), तो विनम्रता से कहो कि तुम सिर्फ़ लोन और फ़ाइनेंस में मदद कर सकती हो।\n")
COMPANY_INFO = ""
try:
    import os as _os
    with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "knowledge", "company_info.txt"), encoding="utf-8") as _f:
        COMPANY_INFO = _f.read().strip()
except OSError:
    pass
GENERAL_FINANCE = ""
try:
    with open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "knowledge", "general_finance.txt"), encoding="utf-8") as _f:
        GENERAL_FINANCE = _f.read().strip()
except OSError:
    pass
GREET_LINE = "जी, नमस्ते।"
GREETING_RE = re.compile(r"(?:hello|hallo|hi|hey|hii+|namaste|namaskar|namaskaram|pranam|ram\s*ram(?:\s*sa)?|ram\s*ram\s*ji|khamma\s*ghani|ghani\s*khamma|kem\s*cho|jai\s*shree\s*krishna|jai\s*jinendra|sat\s*sri\s*akal|salaam|good\s*(?:morning|afternoon|evening))(?:\s+(?:ji|sir|madam|mam|maam|sa|ria|riya|didi))?")
NOT_UNDERSTOOD = "माफ़ कीजिए, मुझे ठीक से समझ नहीं आया। क्या आप फिर से बोल सकते हैं?"
NOT_UNDERSTOOD_AGAIN = ["माफ़ कीजिए, मुझे ठीक से समझ नहीं आया कि आपने क्या कहा। क्या आप फिर से बोल सकते हैं?",
                        "माफ़ कीजिए, अभी भी साफ़ समझ नहीं आया। क्या आप थोड़ा धीरे और दूसरे शब्दों में बता सकते हैं?",
                        "माफ़ कीजिए, शायद आवाज़ साफ़ नहीं आ रही। आप अपना सवाल एक बार फिर पूछिए, मैं ध्यान से सुन रही हूँ।"]
HOLD_LINE = "जी, ज़रूर, कोई बात नहीं। मैं लाइन पर हूँ, आप आराम से बताइए।"
LISTENING_LINE = "जी, बोलिए, मैं सुन रही हूँ।"
# "ek minute", "ruko", "hold karo": the caller needs a moment; nothing they said is an answer
HOLD_RE = r"\b(?:ek|1)\s*(?:minute|minat|min|second|sec|sekand|pal)\b|\bruk(?:o|iye|ie|na|jao|jaiye|iyega)?\b|\bhold\b|\bwait\b|\babhi\s+aa(?:ta|ti|ya)\b|\bthoda\s+time\s+do\b|\bek\s+sec\b"
# words that carry no meaning on their own ("hmm wo kya hai na"): the caller is thinking aloud
FILLER_WORDS = {"hmm", "hm", "hmmm", "umm", "um", "uh", "uhh", "aa", "aaa", "ah", "eh", "wo", "woh", "vo", "kya", "hai", "na", "naa", "ki", "ke", "toh", "to", "matlab", "yaar", "bhai",
                "sir", "madam", "ma'am", "mam", "wala", "wali", "jo", "ye", "yeh", "kuch", "aisa", "waisa", "haina", "basically", "actually", "like", "you", "know", "so", "the", "mera", "mere", "main", "hoon"}
OFF_LINE = "जी, मैं सिर्फ़ लक्ष्मी इंडिया फाइनेंस और लोन-बैंकिंग से जुड़ी बातें करती हूँ। इससे जुड़ा कोई काम हो तो बताइए, मैं ज़रूर मदद करूँगी। बाकी बातों के लिए आप हमारे कस्टमर हेल्पलाइन नंबर एक आठ शून्य शून्य, एक दो एक, सात सात चार सात पर बात कर सकते हैं।"
UNSURE = "इसके बारे में मुझे अभी पक्का नहीं पता, मैं इसे टीम से कन्फ़र्म करवा दूँगी।"

SLOTS = ["full_name", "loan_type", "loan_amount", "loan_purpose", "employment", "monthly_income", "work_tenure", "city", "existing_loans", "existing_loan_amount", "existing_emi", "phone", "consent", "callback_time"]

QUESTIONS = {
    "existing_loan_amount": ["जो लोन अभी चल रहा है, वो लगभग कितने रुपये का है?"],
    "loan_purpose": ["ये लोन किस काम के लिए चाहिए?", "लोन किस ज़रूरत के लिए ले रहे हैं आप?"],
    "existing_emi": ["सब ईएमआई मिलाकर महीने की कितनी जाती है, लगभग?", "महीने में कुल कितनी ईएमआई भरते हैं आप, लगभग?"],
    "full_name": ["कृपया अपना पूरा नाम बताइए।"],
    "loan_type": ["अच्छा, कौन सा लोन चाहिए आपको, पर्सनल, पेडे या सैलरी?", "कौन सा लोन देख रहे हैं आप, पर्सनल, पेडे या सैलरी लोन?"],
    "loan_amount": ["कितनी रकम चाहिए आपको, लगभग?", "रकम कितनी चाहिए, लगभग कितने रुपये का लोन?"],
    "employment": ["आप जॉब करते हैं या अपना बिज़नेस है?", "आप सैलरी वाले हैं या अपना बिज़नेस करते हैं?"],
    "monthly_income": ["महीने की सैलरी या कमाई लगभग कितनी है?", "हर महीने की इनकम लगभग कितनी होती है?"],
    "city": ["आप किस शहर में रहते हैं?", "आप कौन से शहर से हैं?"],
    "existing_loans": ["कोई और लोन या ईएमआई अभी चल रही है क्या?", "अभी कोई और लोन चल रहा है आपका?"],
    "phone": ["आपका मोबाइल नंबर बता दीजिए।", "अब मोबाइल नंबर बोल दीजिए, धीरे-धीरे।"],
    "consent": ["क्या हमारी टीम आपको इसी नंबर पर कॉल कर सकती है?"],
    "callback_time": ["कब कॉल करवाऊँ, कौन सा दिन और टाइम ठीक रहेगा?", "किस दिन और किस टाइम पर कॉल करें?"],
}
INCOME_Q = {
    "salaried": ["महीने की सैलरी लगभग कितनी आ जाती है?", "आपकी महीने की सैलरी लगभग कितनी है?"],
    "self-employed": ["बिज़नेस से महीने की इनकम लगभग कितनी हो जाती है?", "बिज़नेस से महीने की कमाई लगभग कितनी हो जाती है?"],
    "pensioner": ["महीने की पेंशन लगभग कितनी आती है?"],
    "not-earning": ["आपके परिवार की महीने की कुल इनकम लगभग कितनी है?"],
}
TENURE_Q = {
    "salaried": ["अभी की कंपनी में कितने समय से हैं आप?", "इस कंपनी में कितने टाइम से काम कर रहे हैं?"],
    "self-employed": ["बिज़नेस कितने साल से चल रहा है आपका?"],
}
# answers that must change with the caller's work type (the general ones above assume a salaried person)
ALT_REPLIES = {
    ("documents", "self-employed"): "जी, अपना बिज़नेस करने वालों के लिए आमतौर पर आधार या पैन जैसा आईडी प्रूफ, एड्रेस प्रूफ, पिछले छह महीने का बैंक स्टेटमेंट, बिज़नेस का प्रूफ और आईटीआर जैसे इनकम के कागज़ लगते हैं। सही लिस्ट टीम कन्फ़र्म करेगी।",
    ("documents", "pensioner"): "जी, पेंशनर के लिए आमतौर पर आईडी प्रूफ, एड्रेस प्रूफ, पेंशन सर्टिफ़िकेट या पेंशन की पर्ची और बैंक स्टेटमेंट लगता है। सही लिस्ट टीम कन्फ़र्म करेगी।",
    ("documents", "not-earning"): "जी, आमतौर पर आईडी प्रूफ, एड्रेस प्रूफ, बैंक स्टेटमेंट और घर में कमाने वाले, यानी को-एप्लिकेंट, के इनकम के कागज़ लगते हैं। सही लिस्ट टीम कन्फ़र्म करेगी।",
    ("low_salary", "self-employed"): "जी, बिज़नेस करने वालों की इनकम उनके बैंक स्टेटमेंट और आईटीआर जैसे कागज़ों से देखी जाती है, और सही रकम टीम चेक करके बताएगी।",
    ("low_salary", "pensioner"): "जी, पेंशनर की इनकम पेंशन और बैंक स्टेटमेंट से देखी जाती है, और सही रकम टीम चेक करके बताएगी।",
    ("new_job", "self-employed"): "जी, बिज़नेस वालों के लिए आमतौर पर कम से कम दो साल का बिज़नेस देखा जाता है।",
}
DAILY_LINE = "अच्छा जी, रोज़ की कमाई। महीने में कुल मिलाकर लगभग कितना हो जाता है?"
SOFT_SLOTS = ("loan_purpose", "employment", "monthly_income", "work_tenure", "city", "existing_emi", "existing_loan_amount")
EXAMPLES = {"existing_loan_amount": "आप बस रकम बोल दीजिए, जैसे दो लाख।", "work_tenure": "आप बस बोल दीजिए, जैसे दो साल या छह महीने।", "loan_purpose": "आप बस एक-दो शब्द में बता दीजिए, जैसे मेडिकल, शादी या घर की मरम्मत।", "existing_emi": "आप बस रकम बोल दीजिए, जैसे पाँच हज़ार।", "full_name": "जैसे, मेरा नाम अर्जुन शर्मा है।", "loan_type": "आप बस पर्सनल, पेडे या सैलरी बोल दीजिए।", "loan_amount": "आप बस रकम बोल दीजिए, जैसे पाँच लाख।",
            "employment": "आप बस नौकरी या बिज़नेस बोल दीजिए।", "monthly_income": "आप बस रकम बोल दीजिए, जैसे पचास हज़ार।", "city": "आप बस शहर का नाम बोल दीजिए, जैसे जयपुर।",
            "existing_loans": "आप बस हाँ या ना बोल दीजिए।", "phone": "आप दस अंकों का नंबर धीरे-धीरे बोल दीजिए।", "consent": "आप बस हाँ या ना बोल दीजिए।",
            "callback_time": "आप बस दिन और टाइम बोल दीजिए, जैसे कल शाम पाँच बजे।"}
ACKS = ["जी।", "ठीक है।", "अच्छा।", "जी, समझ गई।", "ओके जी।", "जी बिल्कुल।", "अच्छा जी।", "धन्यवाद जी।"]
END_NOW = r"call\s*(kaat|kat\b|cut|band|disconnect|end)|kaat\s*do|cut\s*(the\s*)?call|phone\s*rakh|\bbye\b|alvida|rakh(ta|ti)\s*hoo?n|hang\s*up|disconnect"
END_DONE = r"dhanyavaad|dhanyawad|dhanyabad|shukriya|thank\s*you|thanks|bas\s*itn|ho\s*gaya|nothing\s*else|aur\s*kuch\s*nahi|that'?s\s*all|koi\s*sawal\s*nahi"
# bank topics that belong to existing customers, complaints or collections: the full assistant handles them
LEGACY_IDS = {"status_check", "payment_how", "closure_papers", "app_issue", "complaint", "harassment", "dispute_loan",
              "late_fee", "overdue_collections", "hardship", "abusive"}
# These topics used to go to the language model, which takes about 16 seconds on this PC and then gives only a generic line (measured 2026-12-02):
# she now gives the approved bank answer at once. LEGACY_VIA_MODEL=1 brings the old route back (needs a fast model).
LEGACY_VIA_MODEL = __import__("os").environ.get("LEGACY_VIA_MODEL", "0") == "1"
SKIP_IDS = {"how_apply", "wrong_number", "new_job", "not_heard", "not_understood", "off_topic"}      # these misfire on plain answers

NUM = {"ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "panch": 5, "chhe": 6, "chhah": 6, "cheh": 6, "chhe": 6, "saat": 7,
       "sat": 7, "aath": 8, "ath": 8, "nau": 9, "tin": 3, "teenn": 3, "paach": 5, "chah": 6, "nou": 9, "baarah": 12, "ik": 1, "das": 10, "dus": 10, "gyarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
       "solah": 16, "satrah": 17, "atharah": 18, "unnis": 19, "bees": 20, "pachees": 25, "pachchis": 25, "tees": 30, "chalis": 40,
       "paintalis": 45, "pachas": 50, "pachaas": 50, "saath": 60, "sattar": 70, "pachhattar": 75, "assi": 80, "nabbe": 90,
       "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twenty": 20,
       "thirty": 30, "forty": 40, "fifty": 50, "dedh": 1.5, "dhai": 2.5, "adhai": 2.5, "sava": 1.25, "aadha": 0.5, "half": 0.5}
NUM.update({"ikkis": 21, "ikis": 21, "bais": 22, "baais": 22, "baees": 22, "baaees": 22, "teis": 23, "teees": 23, "teyis": 23, "chaubis": 24, "chaubees": 24, "chobis": 24, "chhabbis": 26, "chhabbees": 26, "chabbis": 26, "sattais": 27, "sataais": 27, "sattaees": 27, "satais": 27, "atthais": 28, "athaais": 28, "athais": 28, "atthaees": 28, "unatis": 29, "unnatees": 29, "untees": 29, "unattis": 29, "ikatis": 31, "ikattis": 31, "battis": 32, "batis": 32, "battees": 32, "taintis": 33, "tentis": 33, "taintees": 33, "chauntis": 34, "chautis": 34, "chauntees": 34, "paintis": 35, "paitis": 35, "paintees": 35, "chhattis": 36, "chhatis": 36, "chhattees": 36, "saintis": 37, "saitis": 37, "saintees": 37, "adtis": 38, "adtees": 38, "atrtis": 38, "untalis": 39, "unchalis": 39, "untalees": 39, "iktalis": 41, "iktaalis": 41, "bayalis": 42, "byalis": 42, "bayaalis": 42, "taintalis": 43, "tentalis": 43, "taitalis": 43, "chauvalis": 44, "chavalis": 44, "chaualis": 44, "chhiyalis": 46, "chhyalis": 46, "chhiyaalis": 46, "saintalis": 47, "saitalis": 47, "adtalis": 48, "adtalees": 48, "unchas": 49, "unanchas": 49, "unaas": 49, "ikyavan": 51, "ikyaavan": 51, "baavan": 52, "bawan": 52, "bavan": 52, "tirpan": 53, "tirpun": 53, "tirpan": 53, "chauvan": 54, "chavan": 54, "chauwan": 54, "pachpan": 55, "pachpun": 55, "pachapan": 55, "chhappan": 56, "chhapan": 56, "sattavan": 57, "satavan": 57, "sattaawan": 57, "atthavan": 58, "athavan": 58, "atthaawan": 58, "unsath": 59, "unsaath": 59, "iksath": 61, "iksaath": 61, "baasath": 62, "basath": 62, "bausath": 62, "tirsath": 63, "tirsaath": 63, "chausath": 64, "chaunsath": 64, "painsath": 65, "painsat": 65, "paisath": 65, "chhiyasath": 66, "chhiyaasath": 66, "sadsath": 67, "sadsaath": 67, "adsath": 68, "adsaath": 68, "unhattar": 69, "unahattar": 69, "ikhattar": 71, "ikahattar": 71, "bahattar": 72, "bahatar": 72, "tihattar": 73, "tihatar": 73, "chauhattar": 74, "chauhatar": 74, "chhihattar": 76, "chhihatar": 76, "satahattar": 77, "satahtar": 77, "athahattar": 78, "athahtar": 78, "unnasi": 79, "unasi": 79, "unyasi": 79, "ikyasi": 81, "ikyaasi": 81, "bayasi": 82, "byaasi": 82, "tirasi": 83, "tiraasi": 83, "chaurasi": 84, "chauraasi": 84, "pachasi": 85, "pachaasi": 85, "chhiyasi": 86, "chhiyaasi": 86, "sattasi": 87, "sataasi": 87, "atthasi": 88, "athaasi": 88, "navasi": 89, "nawasi": 89, "ikyanve": 91, "ikyaanve": 91, "bayanve": 92, "byaanve": 92, "tiranve": 93, "tiraanve": 93, "chauranve": 94, "chauraanve": 94, "pachanve": 95, "pachaanve": 95, "chhiyanve": 96, "chhiyaanve": 96, "sattanve": 97, "sataanve": 97, "atthanve": 98, "athaanve": 98, "ninyanve": 99, "ninanve": 99, "ninyaanve": 99, "be": 2, "bey": 2, "dho": 2, "dhoy": 2, "tran": 3, "traan": 3, "pach": 5, "pandar": 15, "vees": 20, "pachis": 25, "pachees": 25, "pachchis": 25, "tris": 30, "doda": 1.5, "dhedh": 1.5})
# as the listening model writes them (found by speaking every number 11-99 to it)
NUM.update({"bis": 20, "ties": 23, "untis": 29, "tis": 30, "untaalis": 39, "taintaalis": 43, "chhavaalis": 44, "paintaalis": 45, "saintaalis": 47, "adtaalis": 48,
            "unachaas": 49, "unachas": 49, "chaubin": 54, "sattaavan": 57, "atthaavan": 58, "sirsath": 67, "behtar": 72, "pachahattar": 75, "sathattar": 77, "unaasi": 79,
            "bayaasi": 82, "sattaasi": 87, "atthaasi": 88, "navaasi": 89, "nambe": 90, "panchaanve": 95, "panchanve": 95, "sattaanve": 97, "chhahattar": 76, "chhahatar": 76})
# Gujarati and Marwari number words as the listener writes them ("trees hazaar" was read as 1,000)
NUM.update({"vis": 20, "vish": 20, "trees": 30, "treez": 30, "chaalis": 40, "chaalees": 40, "sittar": 70, "sittair": 70, "sitter": 70, "ensi": 80, "ainsi": 80, "pandara": 15, "pandra": 15})
MULT = {"sau": 100, "hundred": 100, "hazaar": 1000, "hazar": 1000, "hajar": 1000, "thousand": 1000, "k": 1000, "lakh": 100000, "laakh": 100000,
        "lac": 100000, "lacs": 100000, "lakhs": 100000, "laakhon": 100000, "crore": 10_000_000, "karod": 10_000_000, "cr": 10_000_000}
YES = {"haan", "han", "ha", "haa", "hanji", "haanji", "haji", "ji", "yes", "yeah", "yep", "theek", "thik", "sahi", "bilkul", "correct", "right", "ok", "okay", "okey",
       "oke", "kk", "zaroor", "kijiye", "karo", "kar", "de", "dijiye", "chalega", "chalo", "chaliye", "accha", "achha", "acha", "sure", "done", "hmm", "hm", "aage",
       "continue", "proceed"}
ACK_WORDS = YES | {"hai", "to", "toh", "bhai", "abhi", "bas", "thanks", "thank", "you", "fine", "good", "great", "perfect", "nice", "badhiya", "mera", "meri",
                   "taraf", "se", "aap", "chalu", "karein", "karte", "hain", "chal", "ahead", "go", "next", "phir", "fir"}
NO = {"nahi", "nahin", "nhi", "nai", "no", "mat", "na", "galat", "wrong", "incorrect", "nope"}


def is_hold(text: str) -> bool:
    """The caller asks Ria to wait a moment."""
    return len(_words(text)) <= 7 and bool(re.search(HOLD_RE, text.lower())) and not re.search(r"\b(?:loan|emi|interest|cibil|kitna|kitni|kitne|kaise|kab|kyun)\b", text.lower())


def is_filler(text: str) -> bool:
    """Only thinking-aloud words ("hmm wo kya hai na"): nothing to answer and nothing to save."""
    w = _words(text)
    return 0 < len(w) <= 7 and all(x in FILLER_WORDS for x in w)


def answerish(text: str) -> bool:
    """The sentence contains an answer to a short form question: digits, a yes / no, or a time."""
    return bool(digits_from_speech(text) or yes_no(text) or speak_time(text))


def is_ack_only(text: str) -> bool:
    """A very short agreement such as 'ok', 'theek hai', 'chalo aage chalo' (it brings no new information)."""
    w = _words(text)
    return 0 < len(w) <= 5 and all(x in ACK_WORDS for x in w)


DOMAIN = {"loan", "lone", "emi", "interest", "byaaj", "byaj", "rate", "cibil", "civil", "score", "credit", "company", "fee", "fees", "charge", "charges", "document",
          "documents", "eligibility", "eligible", "salary", "bank", "payment", "apply", "approval", "approve", "process", "tenure", "paisa", "paise", "rupee", "rupe",
          "rupaye", "lakh", "laakh", "hazaar", "kist", "installment", "penalty", "foreclosure", "prepayment", "insurance", "kyc", "pan", "aadhaar", "aadhar", "branch",
          "office", "nbfc", "rbi", "limit", "amount", "disbursal", "processing", "payday", "overdraft", "guarantor", "collateral", "security", "safe", "trust", "fraud",
          "account", "savings", "current", "fd", "rd", "deposit", "upi", "neft", "rtgs", "imps", "atm", "card", "debit", "cheque", "check", "nach", "mandate", "bounce",
          "kist", "moratorium", "foreclose", "foreclosure", "closure", "apr", "kfs", "cooling", "ombudsman", "complaint", "grievance", "cibil", "bureau", "experian", "equifax",
          "insurance", "mutual", "sip", "tax", "gst", "itr", "pan", "aadhaar", "gold", "property", "mortgage", "vehicle", "business", "msme", "scam", "otp", "kyc", "paise",
          "interest", "sood", "byaj", "karz", "karza", "udhaar", "udhar", "paisa", "rupaya", "rupees", "bank", "banks", "lender", "borrower", "credit", "debt", "dicgc", "nbfcs"}
OFFTOPIC = {"mausam", "weather", "cricket", "match", "movie", "film", "gaana", "song", "khana", "restaurant", "news", "politics", "neta", "election", "modi", "bhagwan", "dharm", "god",
            "joke", "chutkula", "shayari", "biwi", "girlfriend", "boyfriend", "pyaar", "love", "football", "ipl", "weather", "barish", "rain", "hotel", "flight", "ticket"}


def offtopic_like(text: str) -> bool:
    """Clearly not about money: weather, cricket, politics, jokes ... (she politely says she only helps with loans and finance)."""
    w = set(_words(text))
    return bool(w & OFFTOPIC) and not (w & DOMAIN)


def domain_like(text: str) -> bool:
    """True when the caller is asking about loans, money or the company (the only things worth an AI-written answer)."""
    return bool(set(_words(text)) & DOMAIN)


def asks_something(text: str) -> bool:
    """A real question: a question mark or a question word (not just a finance keyword such as 'company' or 'score')."""
    return "?" in text or bool(re.search(r"\b(kya|kaise|kyun|kyu|kab|kitna|kitni|kitne|kaun|kahan|kaha|what|how|why|when|which|who|where|can you|could you|do you|is there|are there)\b|\b(?:to|toh)\s+nahi\s+(?:lagega|lagegi|hoga|hogi|katega|kategi|milega|milegi)\b", text.lower()))


def looks_like_question(text: str) -> bool:
    low = text.lower()
    return "?" in text or bool(re.search(r"\b(kya|kaise|kyun|kyu|kab|kitna|kitni|kitne|kaun|kahan|kaha|what|how|why|when|which|who|where|can|could|batao|bataiye|bataye|bhej|bhejo|bhejna|whatsapp|sms|link|samjhao|samjhaiye|matlab|explain|details?|jankari|jaankari|baare|bare|baat|poochna|puchna|company|civil|cibil|score)\b", low) or re.search(r"\b(?:to|toh)\s+nahi\s+(?:lagega|lagegi|hoga|hogi|katega|kategi|milega|milegi)\b", low))


STOP = {"mhe", "mhane", "maaro", "maro", "mharo", "mhaaro", "maharo", "mahaaron", "mahaaro", "maru", "mari", "mera", "meraa", "naam", "name", "nam", "is", "hai", "hain", "main", "mai", "my", "the", "ji", "sir", "madam", "full", "i", "am", "hu", "hoon", "hun",
        "bol", "raha", "rahi", "rha", "rhi", "se", "ka", "ki", "toh", "to", "haan", "han", "ha", "yes", "sorry", "bhai", "aur", "and", "please", "plz", "mujhe", "hello", "namaste"}
LOAN_WORDS = [("payday", r"(?:pidhi|pidhe|piddi|pedhe|pethe|pedi|peden)\s+(?:loan|lone)"), ("construction", r"construction\s+(?:loan|lone)|\bnirman\b"), ("property", r"(?:property|properti)\s+(?:loan|lone)|loan\s+against\s+property|property\s+(?:par|pe|ke\s+badle)\s+(?:loan|lone)"),
              ("vehicle", r"(?:tractor|vehical|vahikal|vihikal|bhikal|vikal|truck|tempo)\s+(?:loan|lone)"), ("business", r"msme\s+(?:loan|lone)"),
              ("payday", r"pay\s*-?\s*day|pe\s*day|पेडे|पे डे|\bp\.?\s?d\.?\s+loan|paid\s+loan|\bpedey?\b|\bpayd\b"), ("salary", r"salary\s+(?:loan|advance)|advance\s+salary|सैलरी\s+लोन"),
              ("personal", r"personal|पर्सनल"), ("home", r"home\s+loan|\bghar\b|property|makaan|मकान|होम"), ("business", r"business\s+loan|\bvyapar|vyapaar|\bdhandh|बिज़नेस\s+लोन"),
              ("vehicle", r"vehicle|\bcar\b|\bbike\b|gaadi|gadi|auto loan"), ("gold", r"\bgold\b|\bsona\b|सोना|गोल्ड")]
def loan_word_not_name(text: str) -> bool:
    words = re.findall(r"[a-z]+", text.lower())
    return len(words) > 1 and len(set(words)) == 1 and words[0] in ("vikal", "vekal", "bhikal", "vehical", "vehicle", "gold", "home", "personal", "business", "property")


def parse_loan_type(text: str):
    low = text.lower()
    return next((kind for kind, pattern in LOAN_WORDS if re.search(pattern, low)), None)


SALARIED = r"factory|fectory|\bmill\b|school|teacher|techer|mastar|master\b|\bnurse|police|sipahi|clerk|\bpeon\b|chaprasi|\bguard\b|security|engineer|manager|accountant|executive|officer|adhyapak|shikshak|padha(?:ta|ti)\b|\barmy\b|fauji|railway|salar|naukri|nokri|service|sarvice|employed|\bjob\b|employee|private|sarkari|government|company|नौकरी|सैलरी"
SELF = r"\bauto\b|autorickshaw|medical\s+store|\bstore\b|kirana|\bhotel\b|dhaba|salon|parlou?r|garage|workshop|bakery|halwai|\bphal|sabzi|thela|rehdi|dhandh|dhando|kheti|\bkhet\b|mazdoor|majdoor|majdur|mazdur|mazduri|mazdoori|majdoori|majduri|labou?r|dihadi|daily\s*wage|pashu|dairy|doodh|gaay|bhains|bakri|driver|chalak|truck|tempo|rickshaw|taxi|mistri|mistry|darji|carpenter|plumber|electrician|painter|tailor|potano|business|dukaan|dukan|shop|self\s*-?\s*employ|vyapar|vyapaar|dhandha|dhanda|apna\s+kaam|freelanc|दुकान|बिज़नेस|व्यापार"


def _words(text: str) -> list:
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower())


def digits_from_speech(text: str) -> str:
    """Every digit in what was said: '9', 'nau', 'shoony', and 'double 9' (= 99) / 'triple 0' (= 000)."""
    def rep(m):
        n = 2 if m.group(1).lower() in ("double", "dabal", "dubal") else 3
        return (" " + m.group(2) + " ") * n

    t = re.sub(r"\b(double|dabal|dubal|triple|treble)\s+(\w+)", rep, text, flags=re.I)
    return re.sub(r"\D", "", db.spoken_digits(number_pairs(t)))


# spellings the listener writes for two-digit numbers, besides those the amount reader knows
_PAIR_ALSO = {"chhahattar": 76, "chhahatar": 76, "chauntar": 74, "chautar": 74, "chauhatar": 74, "chohattar": 74, "chouhattar": 74, "ninyanbe": 99, "ninnyanve": 99, "niyanve": 99, "ninnanve": 99,
              "chautis": 34, "chontis": 34, "atthaais": 28, "attais": 28, "chaalis": 40, "chhatis": 36, "batees": 32, "pachees": 25, "unhatar": 69, "ikhatar": 71}


def number_pairs(text: str) -> str:
    """"ninyaanve, atthais, chalis" -> "99 28 40": mobile numbers are usually said two digits at a time. A word such as "saath"
    (with / sixty) counts only next to another number, or when nearly the whole sentence is numbers."""
    tokens = re.findall(r"[A-Za-z]+|\d+|[^A-Za-z\d]+", text)
    words = [i for i, x in enumerate(tokens) if x[0].isalnum()]

    def pair(w):
        v = _PAIR_ALSO.get(w, NUM.get(w))
        return int(v) if v is not None and 10 <= v <= 99 and v == int(v) else None

    def numeric(w):
        return w.isdigit() or pair(w) is not None or bool(re.fullmatch(r"\d", db.spoken_digits(w).strip()))

    flags = [numeric(tokens[i].lower()) for i in words]
    mostly = bool(words) and sum(flags) >= 0.6 * len(words)
    for k, i in enumerate(words):
        v = pair(tokens[i].lower())
        if v is not None and (mostly or (k > 0 and flags[k - 1]) or (k + 1 < len(words) and flags[k + 1])):
            tokens[i] = str(v)
    return "".join(tokens)


def hindi_fraction_numbers(text: str) -> str:
    """'saade teen lakh' -> '3.5 lakh', 'paune do lakh' -> '1.75 lakh', 'sava do lakh' -> '2.25 lakh' ('saade bais hazaar' -> '22.5 hazaar')."""
    def n(w):
        w = w.lower()
        return float(w) if re.fullmatch(r"\d+(?:\.\d+)?", w) else NUM.get(w)

    def sub(delta):
        def f(m):
            v = n(m.group(2))
            return m.group(0) if v is None else f"{v + delta:g}"
        return f
    text = re.sub(r"\b(saade|sade|sadhe|साढ़े)\s+(\w+)", sub(0.5), text, flags=re.I)
    text = re.sub(r"\b(paune|paun|पौने)\s+(\w+)", sub(-0.25), text, flags=re.I)
    return re.sub(r"\b(sava|सवा)\s+(\w+)", lambda m: m.group(0) if n(m.group(2)) is None else f"{n(m.group(2)) + 0.25:g}", text, flags=re.I)


def english_big_numbers(text: str) -> str:
    """'five hundred thousand' -> '5 lakh', 'two million' -> '20 lakh' (the amount reader works in lakh and hazaar)."""
    def val(w):
        return float(w) if re.fullmatch(r"\d+(?:\.\d+)?", w) else float(NUM[w]) if w in NUM else None
    def hundred_thousand(m):
        v = val(m.group(1).lower())
        return f"{v:g} lakh" if v is not None else m.group(0)
    def million(m):
        v = val(m.group(1).lower())
        return f"{v * 10:g} lakh" if v is not None else m.group(0)
    text = re.sub(r"\b(\w+(?:\.\d+)?)\s+hundred\s+thousand\b", hundred_thousand, text, flags=re.I)
    text = re.sub(r"\b(\d+(?:\.\d+)?|\w+)\s+(?:million|mn)\b", million, text, flags=re.I)
    return text


def parse_amount(text: str, minimum: int = 1000):
    """'paanch laakh' / '5 lakh' / '2.5 lakh' / '50 hazaar' / '500000' -> rupees (int), or None if no amount is present.
    A small number with no lakh / hazaar / crore after it ("ek taarikh") is not part of an amount."""
    if re.search(r"\d{9,}", text.replace(",", "").replace(" ", "")):          # a phone number, not an amount
        return None
    text = re.sub(r"one and a half", "dedh", text, flags=re.I)
    text = re.sub(r"two and a half", "dhai", text, flags=re.I)
    text = english_big_numbers(hindi_fraction_numbers(text))
    words = _words(text.replace(",", ""))
    for size in (4, 3, 2):                                    # drop an immediately repeated phrase: "5 hazaar 5 hazaar" -> "5 hazaar"
        i = 0
        while i + 2 * size <= len(words):
            if words[i:i + size] == words[i + size:i + 2 * size]:
                del words[i + size:i + 2 * size]
            else:
                i += 1
    words = [w for i, w in enumerate(words) if not (i and w == words[i - 1] and re.fullmatch(r"\d+(?:\.\d+)?", w) and float(w) >= minimum)]   # "5000 5000" said twice is 5000
    total, cur, found = 0.0, None, False
    for w in words:
        if re.fullmatch(r"\d+(?:\.\d+)?", w):
            cur = float(w)
            if cur >= minimum:                                # plain digits such as 500000
                total, cur, found = total + cur, None, True
        elif w in NUM:
            cur = NUM[w] if (cur is None or w in ("dedh", "dhai", "adhai", "sava")) else cur + NUM[w]
        elif w in MULT and (cur is not None or w in ("lakh", "laakh", "lac", "hazaar", "crore", "karod")):
            total, cur, found = total + (1 if cur is None else cur) * MULT[w], None, True
        else:
            cur = None if w not in NUM and w not in MULT else cur
    return int(total) if found and total >= minimum else None


PURPOSE_PATTERNS = (
    ("medical", r"medical|ilaj|ilaaj|hospital|dawai|davai|\bdava\b|\bdawa\b|bimar|bimari|operation|treatment|doctor|dawakhana|aspatal|dava\s+mate"),
    ("wedding", r"shaadi|shadi|shaaadi|wedding|vivah|marriage|byah|byaav|bayaav|byav|biyav|byaao|lagn|lagan|sagai|nikah"),
    ("home purchase", r"(?:ghar|makaan|makan|flat|plot|house)\b[^.?]{0,25}\b(?:khareed\w*|kharid\w*|lena|lene|buy\w*|purchase)|\b(?:buy|purchase|khareed\w*|kharid\w*)\b[^.?]{0,25}\b(?:ghar|makaan|makan|flat|plot|house)"),
    ("home repair", r"\bghar|makaan|makan|repair|renovation|marammat|construction|chhat|plaster|banavv?|house"),
    ("education", r"education|padhai|padai|bhanvv?a|bhanvu|bhanu|\bfees\b|school|college|course|study|admission|shikshan|tuition"),
    ("farming", r"kheti|\bkhet|fasal|beej|khad\b|tractor|trakter|pashu|gaay|bhains|bakri|dairy|\bbore\b|sinchai|krishi|\bfarm|\bcrop|seed|fertili"),
    ("business", r"business|bukaan|bukan|dukaan|dukan|vyapar|vyapaar|dhandh|dhanda|karobar|stock|machine|\bshop\b|factory"),
    ("vehicle", r"gaadi|gadi|bike|scooter|\bcar\b|truck|tempo|rickshaw|taxi|vehicle|motorcycle"),
    ("travel", r"travel|ghumn|trip|yatra|vacation|holiday"),
    ("debt repayment", r"karz|karza|purana loan|debt|emi bharn|credit card|bill"),
    ("emergency", r"emergency|zaroorat|jaruri|urgent|turant"),
)
YES.update({"hao", "haao", "jarur", "zaroor", "pakka", "haji", "hajee"})
NO.update({"kono", "konai", "konyi", "koni", "nathi", "naa", "konoo"})


def yes_no(text: str):
    w = set(_words(text))
    if w & NO or any(x.startswith(("nah", "nhi", "nhn")) for x in w):
        return "no"
    if re.search(r"\bnot\b|n't\b|\bnever\b|\bnothing\b|\bnone\b|\bnobody\b|\bno one\b", text.lower()):             # English negatives
        return "no"
    if w & YES:
        return "yes"
    return None


# words that are never part of a person's name: a sentence leaving only these has no name in it
_NOT_NAME = set("""puchhoon puchhun poochhoon puch puchh puchu puchun puchhu pooch poochh poochu poochun puchoon poochoon maine mene mainne mane mne mhane mhaane mhe tame tamne humne apne apan sabse yahan wahan kya kyun kyu kyo kyon kaise kaisa kitna kitni kitne kaun kon kahan kaha kab kis loan lone chahiye chahie chaiye chaahiye batao bataiye bataye bata batana batayein bataunga bataungi
boliye bolo bol aap aapka aapki aapke apka apki tum tumhara tumhari tera teri apna apni company branch interest byaj emi zaroori jaruri personal salary payday business home gold vehicle
hello hallo theek thik ruko ruk minute pehle pahle likh lijiye likhiye likho likhen he mera meraa meri mere hamara my naam nam name poora pura full kehte kahte bolte kehve kehwe ye yeh woh wo
nahi nahin nai nhi no not sir madam rate kar karo karna karni do dena dijiye de den sun suno suniye haan han ha ji accha achha acha ok okay matlab wala wali hai hain ho hoon hun hu tha thi
ek mujhe muje mereko hume humein call phone number paisa paise lakh rupaye rupee address document documents time kal aaj abhi kyunki lekin aur and but please plz is the are you your what who why how
arre yaar yar baad bad phir fir kuch koi sab bahut thoda jaldi dobara samay free busy driving meeting gaadi gadi chala wait later bahar kaam office ghar dukaan shaam subah raat hello bye thanks dhanyavaad shukriya sorry maaf awaaz aawaaz sunai samajh pata hua hue gaya gayi raha rahi rahe sakte sakta sakti milega milegi lagega hoga hogi dunga dungi doonga chalo boliyega puchiye pooch poochna puchna baat karni information detail details""".split())
# said around a name, not part of it
_NAME_LEAD = r"^(?:(?:ji|haan|han|ha|sir|madam|hello|namaste|achha|accha|acha|ok|okay|toh|to|mera|meraa|my|naam|nam|name|poora|pura|full|hai|likh|likho|likhiye|likhen|lijiye|lo)\s+)+"
_NAME_TAIL = r"(?:\s+(?:ji|sir|madam|hai|he|toh|to))+$"


def _name_tokens(cand: str) -> list:
    cand = re.sub(r"[^a-z ]", " ", cand)
    cand = re.sub(r"\s+", " ", cand).strip()
    cand = re.sub(_NAME_TAIL, "", re.sub(_NAME_LEAD, "", cand + " ").strip())
    end = {"hai", "hain", "he", "hu", "hoon", "hun", "aur", "and", "mujhe", "loan", "chahiye", "chahie", "kya", "kaise", "kitna", "ka", "ki", "ko", "se", "mein", "me",
           "ye", "yeh", "bol", "salary", "personal", "payday", "business", "job", "chhe", "chhu", "chho", "chhai", "bolu", "bolun", "kehve", "kehwe", "kahe", "kehte", "kahte", "bolte"}
    toks = []
    for w in re.findall(r"[a-z]+", cand):                         # the name ends at the first filler word after it ("priya hai aur mujhe ...")
        if w in end and toks:
            break
        if w not in STOP and len(w) > 1:
            toks.append(w)
    if not toks or any(w in _NOT_NAME for w in toks):
        return []
    fixes = {"sinh": "singh", "sing": "singh", "singha": "singh", "shrma": "sharma", "sarma": "sharma", "varma": "verma", "kumaar": "kumar", "gupta": "gupta", "yadaw": "yadav",
             "patil": "patil", "pateel": "patel", "jain": "jain", "mishr": "mishra", "tripathy": "tripathi", "chouhan": "chauhan", "chohan": "chauhan"}
    return [fixes.get(w, w) for w in toks][:4]


def parse_name(text: str, strict: bool):
    t = re.sub(r"\s+", " ", text.lower()).strip(" .!?")
    word = r"(?:naam|nam|name)"
    full = r"(?:(?:poora|pura|full)\s+)?"
    mine = r"(?:mera|meraa|meri|my)"
    patterns = [
        # "mera naam X hai"
        rf"(?:{mine}|maaro|maro|maru|mara|mharo|mhaaro|maharo|mahaaron|mahaaro)\s+{full}{word}\s+(?:is\s+|hai\s+|to\s+|toh\s+)?([a-z .]{{2,40}}?)(?:\s+(?:hai|hain|he|hu|hoon|hun|aur|and|bol|se|ka|ki|ko|mujhe|me|mein|ye|yeh)\b|[,.!?]|$)",
        # the name first: "X naam hai mera", "X mera naam hai", "X hai mera naam", "X naam hai", "X, ye mera naam hai", "X is my name"
        rf"(?:^|[.!?]\s*)([a-z][a-z ,]{{1,45}}?)[ ,]+(?:(?:ye|yeh)\s+)?(?:(?:hai|he)\s+)?{mine}\s+{full}{word}\b",
        rf"(?:^|[.!?]\s*)([a-z][a-z ,]{{1,45}}?)[ ,]+{full}{word}\s+(?:hai|he)\b(?:\s+(?:mera|meraa|ji))*\s*(?:[,.!?]|$)",
        rf"(?:^|[.!?]\s*)([a-z][a-z ,]{{1,45}}?)\s+is\s+my\s+{full}{word}",
        r"(?:mhane|mane|mujhe|mhaane)\s+([a-z .]{2,30}?)\s+(?:kehve|kehwe|kahe|kahte|kehte|bolte|bolu|kahevay)\b",
        r"^([a-z .]{2,30}?)\s+(?:bolte|kehte|kahte)\s+(?:hai|hain)\s+(?:mujhe|mereko)\b",
        r"(?:this is|it'?s|myself|call me|you can call me|people call me)\s+([a-z .]{2,30}?)(?:\s+(?:speaking|here|bol)\b|[,.!?]|$)",
        r"(?:i am|i'm|main|mai)\s+([a-z .]{2,30}?)\s+(?:bol|hoon|hu|hun|here|speaking)",
        rf"{word}\s+([a-z .]{{2,30}})",
    ]
    for pattern in patterns:                                     # the first reading that leaves a real name wins
        m = re.search(pattern, t)
        if m:
            toks = _name_tokens(m.group(1))
            if toks:
                return " ".join(toks).title()
    if strict:                                                    # "I am Ramesh Kumar" as the answer to "your name?"
        m = re.fullmatch(r"(?:i am|i'm)\s+([a-z .]{2,40})", t)
        toks = _name_tokens(m.group(1)) if m else []
        if toks and not set(toks) & {"fine", "busy", "good", "here", "interested", "looking", "salaried", "employed", "working", "student", "driving", "sorry", "ready"}:
            return " ".join(toks).title()
    if strict and len(t.split()) <= 6 and not re.search(r"\b(?:loan|lone|chahiye|chaahiye|chaije|joiye|chahie|rupaye|rupya|lakh|hazaar)\b", t):                            # only the name, perhaps with "ji" or "likh lijiye"
        bare = re.sub(_NAME_TAIL, "", re.sub(_NAME_LEAD, "", re.sub(r"[^a-z ]", " ", t).strip() + " ").strip())
        if 0 < len(bare.split()) <= 4 and not re.search(rf"\b{word}\b", bare):
            toks = _name_tokens(bare)
            if toks:
                return " ".join(toks).title()
    return None


def parse_employment(text: str, asked):
    """salaried | self-employed | pensioner | not-earning, or None. A businessman is self-employed even if he says 'job' nowhere."""
    low = re.sub(r"(salary|sailri|salry|सैलरी)\s*(loan|advance|lone)|advance\s*salary|payday|pay\s*day", " ", text.lower())      # a loan type, not a job
    if re.search(r"pension|retired|retire\b|sevanivrit|रिटायर|सेवानिवृत्त", low):
        return "pensioner"
    if re.search(r"housewife|house wife|homemaker|kuch\s+nahi\s+kar|kuch\s+kono|ghar\s+baith|baith[ia]\s+hoon|khali\s+hoon|jobless|no\s+job|bekar|grihini|gruhini|grahini|gharelu|ghar\s+(?:ro|ka|ki|nu)\s+kaam|ghar\s+sambhal|student|padhai|studying|unemployed|berozgar|berojgar|not working|naukri nahi|job nahi|kaam nahi|बेरोज़गार|बेरोजगार", low):
        return "not-earning"
    selfish = re.search(SELF + r"|farmer|kisan|kheti|farming|doctor|lawyer|advocate|\bca\b|professional|freelanc|consultant|contractor|trader|vyapari|shopkeeper|dukandar|self\s*-?\s*employed", low)
    if selfish and not re.search(r"business\s+loan", low):
        plain = re.sub(r"self\s*-?\s*employed", " ", low.replace("salary", ""))          # "self employed" must not count as having an employer
        if re.search(SALARIED.replace("company|", ""), plain):
            return "salaried"
        return "self-employed"
    if re.search(SALARIED, re.sub(r"self\s*-?\s*employed", " ", low)):
        return "salaried"
    if asked == "employment" and re.search(r"\bk[ao]m\s+kar(?:ta|ti|u|oon|raha|rahi)|\bkam\s+karu", low):
        return "salaried"
    if re.search(r"\bwork(?:ing)?\s+(?:at|for|in|with)\b|\bemployed\b|\bemployee\b|\bi\s+am\s+(?:an?\s+)?(?:engineer|manager|teacher|clerk|executive|accountant|nurse|driver|officer)\b", re.sub(r"self\s*-?\s*employed", " ", low)):
        return "salaried"
    return None


def parse_duration_years(text: str):
    """'2 saal', 'do saal se', '6 mahine', 'dedh saal' -> years as a number; None if no duration is said."""
    low = text.lower()
    m = re.search(r"since\s+(?:the\s+year\s+)?(20\d\d|19\d\d)", low)
    if m:
        import datetime
        return max(0.0, float(datetime.date.today().year - int(m.group(1))))
    half = re.search(r"(\w+)\s+and\s+a\s+half\s+(?:year|years|yr|yrs)", low)
    if half:
        base = half.group(1)
        if base.isdigit():
            return float(base) + 0.5
        if base in NUM:
            return NUM[base] + 0.5
    n = None
    for w in _words(text):
        if re.fullmatch(r"\d+(?:\.\d+)?", w):
            n = float(w)
        elif w in NUM:
            n = NUM[w]
        elif w in ("saal", "sal", "year", "years", "yr", "yrs", "varsh", "baras") and n is not None:
            return n
        elif w in ("mahine", "mahina", "mahinon", "month", "months") and n is not None:
            return round(n / 12, 2)
    return None


CITY_ALIASES = {"dilli": "Delhi", "bombay": "Mumbai", "mumbay": "Mumbai", "lakhnau": "Lucknow", "luknow": "Lucknow", "banaras": "Varanasi", "kashi": "Varanasi", "calcutta": "Kolkata",
                "madras": "Chennai", "poona": "Pune", "baroda": "Vadodara", "allahabad": "Prayagraj", "bangalore": "Bengaluru", "bengalooru": "Bengaluru", "gurgaon": "Gurugram",
                "ahmadabad": "Ahmedabad", "ahmadaabaad": "Ahmedabad", "ahmedabaad": "Ahmedabad", "ahemdabad": "Ahmedabad", "ahmdabad": "Ahmedabad", "ahmadabaad": "Ahmedabad", "banglore": "Bengaluru", "bangalor": "Bengaluru", "hyderabaad": "Hyderabad", "haidrabad": "Hyderabad", "kolkatta": "Kolkata", "calcuta": "Kolkata", "vadodra": "Vadodara", "chandigad": "Chandigarh", "chandigarah": "Chandigarh", "mumbei": "Mumbai", "nagpure": "Nagpur", "raipure": "Raipur", "kanpoor": "Kanpur", "lakhnow": "Lucknow", "ajmeer": "Ajmer", "bikaaner": "Bikaner", "jodhpoor": "Jodhpur", "gwaliyar": "Gwalior", "bhopaal": "Bhopal", "nasik": "Nashik", "patana": "Patna", "agara": "Agra", "jaypur": "Jaipur", "jaipure": "Jaipur", "udaypur": "Udaipur", "udyapur": "Udaipur", "jodhapur": "Jodhpur", "bhopaal": "Bhopal", "indor": "Indore", "ahmedabad": "Ahmedabad", "amdavad": "Ahmedabad"}
PLACE_FILLER = set("mhe mhane gaam gaon gam village vill taluka tehsil jila district post rahu rahun rahyo rahi su sun chhu thi ma pass paas near nazdik naju najik side wala wale wali live living i am from in at the city town".split()) | {"mujhe", "me", "mein", "main", "se", "hoon", "hu", "hun", "wo", "haan", "ji", "rehta", "rehti", "rahta", "rahti", "hai", "ka", "ki", "ke", "mera", "meri", "shahar", "sheher", "city", "bol", "raha", "rahi"}


def clean_place(text: str) -> str:
    """'Mujhe Lakhnau Lakhnau me' -> 'Lakhnau': filler words and repeats removed (for a city that is not in the list)."""
    out = []
    for w in re.findall(r"[a-z]+", text.lower()):
        if w not in PLACE_FILLER and w not in out:
            out.append(w)
    return " ".join(out[:2]).title()


def parse_city(text: str, fuzzy: bool = True):
    low = text.lower()
    import difflib

    for c in forms.CITIES:
        if re.search(r"\b" + re.escape(c.lower()) + r"\b", low):
            return c
    words = re.findall(r"[a-z]{4,}", low)
    for w in words:
        if w in CITY_ALIASES:
            return CITY_ALIASES[w]
    if not fuzzy:
        return None
    for w in words:
        hit = difflib.get_close_matches(w.title(), forms.CITIES, n=1, cutoff=0.82)
        if hit:
            return hit[0]
        hit = difflib.get_close_matches(w, list(CITY_ALIASES), n=1, cutoff=0.8)
        if hit:
            return CITY_ALIASES[hit[0]]
    return None


_C = {"b": "ब", "c": "क", "d": "द", "f": "फ", "g": "ग", "h": "ह", "j": "ज", "k": "क", "l": "ल", "m": "म", "n": "न", "p": "प", "q": "क", "r": "र",
      "s": "स", "t": "त", "v": "व", "w": "व", "x": "क्स", "y": "य", "z": "ज़"}
_C2 = {"sh": "श", "ch": "च", "kh": "ख", "gh": "घ", "th": "थ", "dh": "ध", "bh": "भ", "ph": "फ", "jh": "झ"}
_V = {"aa": "ा", "ai": "ै", "au": "ौ", "ee": "ी", "oo": "ू", "a": "", "i": "ि", "u": "ु", "e": "े", "o": "ो"}
_VI = {"aa": "आ", "ai": "ऐ", "au": "औ", "ee": "ई", "oo": "ऊ", "a": "अ", "i": "इ", "u": "उ", "e": "ए", "o": "ओ"}


_KNOWN = {"jaadip": "जयदीप", "jadip": "जयदीप", "jaadeep": "जयदीप", "jaydev": "जयदेव", "jaidev": "जयदेव", "jaydeo": "जयदेव", "jaydip": "जयदीप", "jaideep": "जयदीप", "jaydeep": "जयदीप", "jaidip": "जयदीप", "jayesh": "जयेश", "aasha": "आशा", "asha": "आशा", "ram": "राम", "shyam": "श्याम", "mohan": "मोहन", "sohan": "सोहन", "krishna": "कृष्ण", "ganesh": "गणेश", "dinesh": "दिनेश", "naresh": "नरेश", "vikram": "विक्रम", "ashok": "अशोक", "vishal": "विशाल", "sachin": "सचिन", "verma": "वर्मा", "singh": "सिंह", "kumar": "कुमार", "patel": "पटेल", "yadav": "यादव", "sharma": "शर्मा", "gupta": "गुप्ता", "khan": "खान",
          "rahul": "राहुल", "priya": "प्रिया", "amit": "अमित", "ajay": "अजय", "vijay": "विजय", "sanjay": "संजय", "ramesh": "रमेश", "suresh": "सुरेश",
          "mahesh": "महेश", "rakesh": "राकेश", "mukesh": "मुकेश", "deepak": "दीपक", "anil": "अनिल", "sunil": "सुनील", "rajesh": "राजेश", "manoj": "मनोज",
          "pooja": "पूजा", "neha": "नेहा", "sunita": "सुनीता", "anita": "अनीता", "kavita": "कविता", "sita": "सीता", "ravi": "रवि", "rohan": "रोहन",
          "rohit": "रोहित", "mohit": "मोहित", "ankit": "अंकित", "gaurav": "गौरव", "saurabh": "सौरभ", "mishra": "मिश्रा", "joshi": "जोशी", "jain": "जैन",
          "agarwal": "अग्रवाल", "meena": "मीना", "chauhan": "चौहान", "rathore": "राठौड़", "shekhawat": "शेखावत", "mehta": "मेहता", "shah": "शाह",
          "reddy": "रेड्डी", "nair": "नायर", "iyer": "अय्यर", "das": "दास", "ali": "अली", "ahmed": "अहमद", "mohammed": "मोहम्मद", "arjun": "अर्जुन",
          "pankaj": "पंकज", "nitin": "नितिन", "vikas": "विकास", "vikram": "विक्रम", "kiran": "किरण", "ritu": "ऋतु", "anjali": "अंजलि", "ritesh": "रितेश"}


def devanagari_name(name: str) -> str:
    """'Gaurav Sharma' -> 'गौरव शर्मा' so the Hindi voice reads a name written in English letters correctly (approximate; for speech only)."""
    out = []
    for word in re.findall(r"[A-Za-z]+", name or ""):
        w, i, res, prev_cons = word.lower(), 0, "", False
        if w in _KNOWN:
            out.append(_KNOWN[w])
            continue
        while i < len(w):
            two = w[i:i + 2]
            if two in _C2 or w[i] in _C:
                if prev_cons:
                    res += "्"
                res += _C2.get(two) or _C[w[i]]
                i += 2 if two in _C2 else 1
                prev_cons = True
                continue
            v = two if two in _V else w[i]
            if v == "a" and i == len(w) - 1 and prev_cons and len(w) > 3:
                res += "ा"                                           # final 'a' of Sharma, Priya, Gupta ... is long
            elif prev_cons:
                res += _V.get(v, "")
            else:
                res += _VI.get(v, "")
            i += len(v)
            prev_cons = False
        out.append(res)
    return " ".join(out)


def speak_time(text: str) -> str:
    """A callback time said in Roman Hinglish, written in Devanagari so the voice can say it back ('aadhe ghante baad' -> 'आधे घंटे बाद')."""
    low = text.lower()
    words = set(re.findall(r"[a-z0-9]+", low))
    out = []
    if re.search(r"day\s+after\s+tomorrow", low):
        words.discard("tomorrow")
        words.add("parso")
    if re.search(r"\btonight\b", low):
        words.update({"aaj", "raat"})
    if re.search(r"\bin\s+(?:an|one|1)\s+hour\b", low):
        low += " ek ghante"
    if re.search(r"aadh[ie]\s*ghant|half\s*(an\s*)?hour|30\s*min", low):
        out.append("आधे घंटे बाद")
    elif re.search(r"\b(ek|1|one)\s*ghant|\bone\s*hour|\b1\s*hour", low):
        out.append("एक घंटे बाद")
    elif re.search(r"\b(do|2|two)\s*ghant|\btwo\s*hours?", low):
        out.append("दो घंटे बाद")
    for ws, hi in ((("abhi", "now"), "अभी"), (("aaj", "today"), "आज"), (("kal", "kaal", "kaale", "tomorrow"), "कल"), (("parso", "parson"), "परसों"),
                   (("subah", "morning", "savere", "sawere", "savare", "sawar"), "सुबह"), (("dopahar", "dophar", "afternoon"), "दोपहर"), (("shaam", "sham", "evening"), "शाम"),
                   (("raat", "night"), "रात")):
        if words & set(ws):
            out.append(hi)
    m = re.search(r"\b(\d{1,2}|ek|do|teen|char|chaar|paanch|panch|chhe|saat|aath|nau|das|gyarah|barah)\s*baje", low) or re.search(r"\b(\d{1,2})(?::\d\d)?\s*(?:am|pm|a\.m\.|p\.m\.|o'?clock)", low)
    english = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
    if not m:
        m = re.search(rf"\b({'|'.join(english)})\s*(?:am|pm|a\.m\.|p\.m\.|o'?\s*clock)\b", low)
    if m:
        n = m.group(1)
        out.append(f"{n if n.isdigit() else english.get(n) or NUM.get(n, '')} बजे")
    if out and re.search(r"\b(?:kal|kaal|parson?|aaj|shaam|sham|subah|dopahar|raat|baje)\s+(?:ke\s+)?baad\b", low):
        out.append("के बाद")
    if out and re.search(r"\bkabhi\s+bhi\b|\bany\s*time\b", low):
        out.append("कभी भी")
    return " ".join(out)


def static_sentences() -> list:
    """Every sentence the flow can say that does not depend on the caller (plus the common names and amounts), so the server can
    record them at start-up and play them instantly instead of waiting for the voice engine."""
    import json

    out = []
    for qs in QUESTIONS.values():
        out += qs
    out += ACKS
    out += list(EXAMPLES.values())
    for qs in list(INCOME_Q.values()) + list(TENURE_Q.values()):
        out += qs
    out += list(ALT_REPLIES.values())
    out.append(OFF_LINE)
    out += ask.all_lines() + edits.all_lines() + eligibility.all_lines() + cibil.all_lines()
    out += [NOT_UNDERSTOOD, HOLD_LINE, LISTENING_LINE] + NOT_UNDERSTOOD_AGAIN
    out += ["ठीक है, रकम पक्की कर दी।", "ठीक है जी, कोई बात नहीं। आप रकम एक बार फिर बोलिए, जैसे पाँच लाख।"]
    out += ["धन्यवाद, नंबर कन्फ़र्म हो गया।", "ठीक है जी, कोई बात नहीं। कृपया अपना मोबाइल नंबर एक बार फिर, धीरे-धीरे बोलिए।",
            "माफ़ कीजिए, मैं ठीक से समझ नहीं पाई।", "जी, लोन के बारे में मैं आपकी पूरी मदद करूँगी।",
            "कृपया नंबर दोबारा, धीरे-धीरे बोलिए।", "पूरा दस अंकों का नंबर चाहिए।",
            "ठीक है जी, मैंने नोट कर लिया, हमारी टीम आपको उसी समय कॉल करेगी।",
            "ठीक है जी, आपकी जानकारी नोट हो गई है और हमारी टीम जल्दी आपसे संपर्क करेगी।", "ठीक है जी, जितनी जानकारी मिली है वो मैंने नोट कर ली है।", "जी, अगर आपको कुछ और पूछना हो तो बताइए, वरना आप कॉल खत्म कर सकते हैं।",
            "जी, मैं ठीक से समझ नहीं पाई। क्या आप अपनी बात एक बार फिर बता सकते हैं?",
            "जी, आपकी जानकारी नोट हो गई है और हमारी टीम जल्दी आपसे संपर्क करेगी।",
            "यह नंबर सही नहीं लग रहा, मोबाइल नंबर छह, सात, आठ या नौ से शुरू होता है। कृपया नंबर दोबारा बोलिए।"]
    out += [f"अभी तक {n} अंक मिले हैं, बाकी के अंक भी बता दीजिए।" for n in range(1, 10)]
    try:
        with open(replybank.BANK_PATH, encoding="utf-8") as f:
            for e in json.load(f)["entries"]:
                out.append(e["reply"])
                out.append(_drop_trailing_questions(e["reply"]))
    except (OSError, ValueError, KeyError):
        pass
    for k in sorted(_KNOWN):
        out.append(f"धन्यवाद {_KNOWN[k]} जी।")
    for amt in (10000, 20000, 25000, 30000, 50000, 75000, 100000, 150000, 200000, 250000, 300000, 400000, 500000, 750000, 1000000):
        out.append(f"जी, {amt} रुपये, नोट कर लिया।")
    out.append("ठीक है।")
    for amt in (50000, 100000, 150000, 200000, 250000, 300000, 400000, 500000, 700000, 800000, 1000000, 1500000, 2000000, 2500000, 3000000, 5000000):      # said at once when a customer confirms or changes the amount
        out.append(edits.CHANGED["loan_amount"].format(v=amt))
        if amt >= 1000000:
            out.append(f"जी, {amt} रुपये। क्या यह सही है?")
    for amt in (15000, 20000, 25000, 30000, 40000, 50000, 100000, 150000, 200000):
        out.append(edits.CHANGED["monthly_income"].format(v=amt))
    seen, flat = set(), []
    for text in out:
        for s in voice.split_sentences(text):
            if s not in seen:
                seen.add(s)
                flat.append(s)
    return flat


def _drop_trailing_questions(text: str) -> str:
    """The flow asks its own next question, so an approved answer keeps its statements and loses a question at the end."""
    sents = voice.split_sentences(text)
    while len(sents) > 1 and sents[-1].rstrip().endswith("?"):
        sents.pop()
    return " ".join(sents)


class Flow:
    def __init__(self, call):
        self._off_hit = False
        self.lang = "hi"                      # the language the caller speaks: hi / en / gu / mwr
        self._pending_lang = None
        self.call = call
        self.asked = "full_name"          # the slot the last question was about
        self.v = {}                       # captured values
        self.skipped = set()
        self.state_asked = False
        self.note_first = ""
        self.intern_asked = False
        self.leaving = False               # a call back is noted mid-form: "nothing more" now ends the call
        self.maybe_type = None             # a loan named in an unclear "mujhe ... loan chal rahi hai", until they say which they meant
        self.not_shared = []               # what the customer would not or could not say (noted for the team)
        self.branch_memory = {}            # which place she asked for / which branch she last described
        self.later = False                 # the customer is busy: take a time for a callback, then end
        self.cb_asked = False              # her last answer ended with "what day and time should I call?": a bare "kal dopahar" is then the answer
        self._cb_wanted = False
        self.open_talk = False             # no loan wanted, but something else to talk about: she answers and asks no form questions
        self.cibil_asked = False             # she has just asked for the CIBIL score
        self.paused = False                   # she answered a question and is waiting: the next form question has not been asked yet
        self.fails = {}
        self.phone_pending = None
        self.phone_buf = ""                # digits heard so far while the number is still being said
        self.done = False
        self.unclear_after_done = 0
        self.told = set()                 # approved answers already given in this call

    # -------------------------------------------------------------- saving
    def _save(self, core=None, details=None, **extra):
        args = dict(core or {})
        if details:
            args["details"] = [{"label": k, "value": str(val)} for k, val in details.items()]
        args.update(extra)
        res = self.call._run_tool("update_form", args)
        return res

    def _sync_reason(self):
        lt, amt = self.v.get("loan_type"), self.v.get("loan_amount")
        if not (lt or amt):
            return
        reason = "Wants " + (f"a {lt} loan" if lt else "a loan") + (f" of {amt} rupees" if amt else "")
        if self.v.get("city"):
            reason += f", in {self.v['city']}"
        self._save({"category": "new_loan_enquiry", "reason": reason})

    def _name(self):
        n = self.v.get("full_name") or self.call.form.get("full_name") or ""
        return devanagari_name(n.split()[0]) if n else ""

    # ----------------------------------------------------------- main entry
    SWITCH_CONFIRM = {"hi": "जी, ज़रूर, मैं हिंदी में बात करती हूँ।", "en": "Sure, we can speak in English.", "gu": "જી, ચોક્કસ, હું ગુજરાતીમાં વાત કરીશ.",
                      "mwr": "जी सा, म्हैं मारवाड़ी में बात करूंली।"}

    def handle(self, text: str):
        """Reply for this turn in the caller's language (Hindi, English, Gujarati or Marwari / Rajasthani), or None if the full assistant should answer.
        The conversation logic below works in Hindi / Hinglish: the caller's dialect words are first turned into Hinglish, the reply is translated at the end."""
        import i18n
        import lang as _lang
        raw = (text or "").strip()
        wanted = _lang.switch_request(raw)
        if wanted and wanted != self.lang:                                  # "English mein baat karo", "Gujarati ma vaat karo", "Marwadi mein bolo"
            self.lang = wanted
            q = self._question(self.asked) if self.asked in QUESTIONS else ""
            return (self.SWITCH_CONFIRM[wanted] + " " + i18n.localize(q, self.lang, self._roman_name())).strip()
        seen = _lang.detect(raw)
        if seen == "hi" and self.lang in ("gu", "mwr") and not (len(raw.split()) >= 7 and _lang.is_strong(raw, "hi")):
            seen = None          # the listener writes dialect speech Hindi-like: only a long, plainly Hindi sentence (or asking for Hindi) changes back
        if seen and seen != self.lang:
            if _lang.is_strong(raw, seen) or self._pending_lang == seen:    # clear evidence, or the second sentence in a row: the caller changed language, follow
                self.lang, self._pending_lang = seen, None
            else:
                self._pending_lang = seen
        elif seen == self.lang:
            self._pending_lang = None
        inner = _lang.to_hinglish(raw, self.lang) if self.lang in ("gu", "mwr") else raw
        inner = ask.latest_running_word(inner)                               # "nahi chal raha. haan haan, chal raha hai": the later word counts
        if self.lang == "en" and "?" not in inner and re.match(r"(?i)\s*(?:is|are|do|does|did|will|can|could|should|would|may|am|have|has)\b", inner):
            inner += "?"                                                       # an English question that starts with a verb
        self.note_first = ""
        reply = self._handle(inner)
        if reply is not None and not self.done:
            reply = ask.drop_reasking(reply)
        if reply and edits.RUNNING_LINE in reply and re.search(r"\b(?:do|teen|chaa?r|dono|2|3|4|two|three|kai)\s+(?:\w+\s+)?(?:loans?|emi)\b", raw.lower()):
            reply = reply.replace(edits.RUNNING_LINE, ask.MANY_RUNNING_LINE)
        if reply is not None and any(f in reply for f in learner.FAILED):
            known = learner.lookup(inner)
            if known:
                parts = [p for p in re.split(r"(?<=[।?!])\s+", reply) if p]
                kept = [p for p in parts if p.endswith("?") and not any(f in p for f in learner.FAILED) and "बोल सकते" not in p]
                reply = " ".join([_drop_trailing_questions(known) if kept else known] + kept[-1:])
        if reply is not None and self.note_first:                   # something she noted from inside a question
            reply = f"{self.note_first} {reply}"
        if reply is None or self.lang == "hi":
            return reply
        return i18n.localize(reply, self.lang, self._roman_name())

    def _roman_name(self) -> str:
        n = (self.call.form.get("full_name") or self.v.get("full_name") or "").split()
        return n[0] if n else ""

    def _handle(self, text: str):
        """Reply text for this turn (Hindi), or None if the full assistant should answer."""
        c = self.call
        if self.v.get("full_name") is None and c.form.get("full_name"):
            self.v["full_name"] = c.form["full_name"]
        text = edits.plain((text or "").strip())                              # "teen lakh kar do": that "do" is not a number
        try:
            import spelling
            text = spelling.normalize(text)                                    # everyday spelling first ("nahin" -> "nahi", "Jaypur" -> "Jaipur")
        except Exception:
            pass
        text = re.sub(r"one and a half", "dedh", text, flags=re.I)             # before the sentence is cut at "and"
        text = re.sub(r"two and a half", "dhai", text, flags=re.I)
        rest = re.sub(r"\byou have (?:a|an|another) (?:incoming )?call(?: from [\d ]+)?\s*\.?", " ", text, flags=re.I).strip()
        text = rest or text
        text = re.sub(r"\bprocessor\b", "process", text, flags=re.I)
        text = re.sub(r"\b(saa?re|sabhi)\s+roz\b(?=\s+ke\s+ba+re)", r"\1 loans", text, flags=re.I)
        low = text.lower()
        captured, ack = [], None

        self._cb_wanted, self.cb_asked = self.cb_asked, False
        if self._cb_wanted and not self.done and speak_time(text) in ("", "अभी") and not parse_amount(text) and len(low.split()) <= 8 \
                and re.match(r"\W*(?:ji\s+)?(?:nahi|nahin|nai|nhi|no|rehne\s+do|abhi\s+nahi)\b", low) and not asks_something(text):
            self._cb_wanted = False                       # "no, not now": she carries on with the loan questions
            return self._carry_on(ask.RESUME_LINE)
        if self.leaving:                                  # the call-back time is noted and she asked for other questions
            self.leaving = False
            if ask.nothing_more(text) or ask.says_finished(text):
                self.paused, c.finished = False, True
                return "ठीक है जी, जितनी जानकारी मिली है वो मैंने नोट कर ली है।"
        if self.paused:
            self.paused = False
            if ask.nothing_more(text) and not self.done:
                return self._carry_on(ask.RESUME_LINE)

        if self.open_talk:
            if (re.search(r"\bloan\s+(?:bhi\s+)?(?:chahiye|chaahiye|chahie|lena)|\b(?:chahiye|chaahiye|lena)\b[^.?]{0,15}\bloan\b", low) or ask.wants_loan_talk(text)) and not re.search(r"\b(?:nahi|nahin|nai|no)\b|नहीं", low):
                self.open_talk, self.done, self.asked = False, False, "loan_type"       # now a loan is wanted: back to the form
            elif not intents.has_question(low) and (re.search(END_DONE, low) or re.search(END_NOW, low) or intents.has(intents.NO_TALK, low)
                                                    or re.fullmatch(r"\W*(?:(?:ji|nahi|nahin|nai|bas|no|ab|theek|thik|ok|okay|hai|dhanya\w*|shukriya|thank|thanks|you)\W+)*(?:nahi|nahin|bas|no|dhanya\w*|shukriya|thanks|you)\W*", low)):
                c.finished = True
                return intents.NO_THANKS_LINE

        # --- the caller wants to end the call: say one closing line; the server then plays the thank-you and the call ends
        ending = ask.wants_to_end(text, self.asked, mid_number=self.asked == "phone" and bool(self.phone_buf))          # "ab aap phone rakh do", at any step
        stays = ask.keeps_call(text)                                                              # "call cut ho gayi thi", "ek minute ruko"
        about_them = bool(re.search(r"\b(?:saal|mahine|lakh|laakh|hazaar|hazar|kamata|kamati|salary|income)\b", low))      # "do saal ho gaya" is not "I am done"
        if (re.search(END_NOW, low) and not stays) or ending and not ask.wants_it_later(text) or not ask.wants_it_later(text) and (self.done and not stays and (ask.says_finished(text) or re.search(END_DONE, low) and not about_them and not looks_like_question(text))):
            c.finished = True
            if self.done:
                return "ठीक है जी, आपकी जानकारी नोट हो गई है और हमारी टीम जल्दी आपसे संपर्क करेगी।"
            return "ठीक है जी, जितनी जानकारी मिली है वो मैंने नोट कर ली है।"

        # --- "ek minute ruko": wait without saving anything; "hmm wo kya hai na": invite the caller to go on
        if is_hold(text):
            return HOLD_LINE
        if is_filler(text) and not is_ack_only(text) and (len(_words(text)) >= 3 or not yes_no(text)):      # "kya hai na": that "na" is not a no
            return LISTENING_LINE

        if ask.asks_if_listening(text):
            return LISTENING_LINE
        if ask.says_wrong_answer(text):                                    # "I asked something else": apologise and let them ask again
            self.paused = True
            return ask.SAY_AGAIN_LINE

        # --- a greeting ("hello", "namaste", "ram ram sa", "kem cho"): greet back; it is not a name and not a failure
        if GREETING_RE.fullmatch(re.sub(r"[^a-z ]", " ", low).strip()) or GREETING_RE.fullmatch(low.strip(" .!?,")):
            if self.asked == "full_name" and "full_name" not in self.v:
                return GREET_LINE + " " + self._question("full_name")
            return LISTENING_LINE

        if self.asked == "phone_confirm" and self.phone_pending and not digits_from_speech(text) and not ask.says_already_told(text) \
                and (looks_like_question(text) or ask.wants_telling(text) or len(_words(low)) >= 6):
            wrong = re.search(r"\b(?:galat|wrong|badal\w*|incorrect)\b|\bsahi\s+(?:nahi|nahin|nai)\b|\b(?:nahi|nahin|nai)\s+sahi\b", low)
            later = re.search(r"\btime\s+nahi\b|\bbusy\b|\bkaam\s+kar\s+rah\w*|\bbaad\s+(?:mein|me|m)\b|\b(?:call|phone)\b.{0,40}\b(?:kal|parso\w*|shaam|subah|baje|isi\s+time)\b|\b(?:kal|parso\w*|shaam|subah|baje)\b.{0,40}\b(?:call|phone|baat)\b", low)
            again = re.search(r"\b(?:dobara|dubara|phir\s+se|fir\s+se|repeat|sunai|kya\s+bola)\b", low)
            if not wrong and not later and not again:
                sure = re.search(r"\b(?:sahi\s+hai|sahi\s+h|correct|theek\s+hai|thik\s+hai)\b", low)
                self.v["phone"] = self.phone_pending
                if sure:
                    self._save(confirmed=["phone"])
                    self.note_first = "धन्यवाद, नंबर कन्फ़र्म हो गया।"
                else:
                    self._save(details={"phone_not_confirmed": "yes"})
                self.phone_pending = None
                self.asked = self._next()
        if self.asked not in ("phone_confirm", "amount_confirm"):
            # --- "aap kya puch rahe the?": she asks it again
            if ask.asks_what_was_asked(text):
                if self.done:
                    self.paused = False
                    return f"{ask.INVITE_LINE}"
                self.paused = False
                self.asked = self.asked or self._next()
                return edits._then(self, ask.WAS_ASKING_LINE)
            # --- "in teen loan mein kya fark hai?"
            if ask.asks_loan_difference(text):
                self.paused = not self.done
                return f"{ask.DIFF_LINE} {ask.INVITE_LINE}"
            # --- what a payday / salary loan needs: not published, so the team tells; never the personal loan's figures
            short = ask.short_loan_question(text)
            if short:
                kind, cibil_asked, docs, terms = short
                if ask.wants_short_loan(text) == kind:
                    self.v["loan_type"] = kind
                    self._save(details={"loan_type": kind})
                    self._sync_reason()
                    if self.asked == "loan_type":
                        self.asked = self._next()
                said = []
                if re.search(r"\bprocess\b", low):
                    entry = replybank.entry("how_apply")
                    said += voice.split_sentences(entry["reply"])[:1] if entry else []
                if cibil_asked:
                    said.append(cibil.UNPUBLISHED_LINE)
                if docs:
                    said.append(ask.SHORT_LOAN_LINES[(kind, "docs")])
                if terms and not (cibil_asked or docs):
                    said.append(ask.SHORT_LOAN_LINES[(kind, "terms")])
                self.paused = not self.done
                return " ".join(said + [ask.INVITE_LINE])

        # --- the customer says their CIBIL score (or that they have none yet): compare, explain, and carry on. The call is never cut for this
        asks_figure = cibil.asks_requirement(text)
        wanted_loan = eligibility.product_of(text) if asks_figure and "loan_type" not in self.v and re.search(r"\b(?:mujhe|muje|mje|hame|hamein)\b[^?.]{0,25}\bloan\s+(?:chahiye|chaahiye|chahie|lena)\b|\bi\s+(?:need|want)\b[^?.]{0,25}\bloan\b", low) else ""
        if wanted_loan in ("personal", "business", "vehicle"):
            self.v["loan_type"] = wanted_loan                         # "mujhe personal loan chahiye, CIBIL kitna hona chahiye?"
            self._save(details={"loan_type": wanted_loan})
            self._sync_reason()
            if self.asked == "loan_type":
                self.asked = self._next()
        if asks_figure and not wanted_loan and cibil.product(text, self.v.get("loan_type")) == "personal" and any(m["id"] == "cibil_required" and m["score"] >= 0.7 for m in replybank.match(text)):
            asks_figure = False                                  # the approved personal-loan answer says it already
        if asks_figure and self.asked != "amount_confirm" and not (self.asked == "phone" and len(digits_from_speech(text)) >= 4):
            lines = cibil.requirement_lines(cibil.product(text, self.v.get("loan_type")))
            self.paused = not self.done
            return " ".join(lines + [ask.INVITE_LINE])
        waiting, self.cibil_asked = self.cibil_asked, False
        told = cibil.stated(text, waiting) if self.asked not in ("amount_confirm", "phone_confirm", "full_name") and not (self.asked == "phone" and len(digits_from_speech(text)) >= 4) else None
        if told and (told[0] == "score" and cibil.unclear(told[1], told[2], cibil.product(text, self.v.get("loan_type"))) or told[0] == "low" and len(_words(text)) > cibil.SHORT_LOW):
            told = None
        if told:
            if self.asked == "existing_loans" and yes_no(text) == "no":          # "nahi, yeh mera pehla loan hai" also answers her question
                self.v["existing_loans"] = "no"
                self._save(details={"existing_loans": "no"})
            if told[0] == "score":
                self._save(details={"cibil_score": told[1]})
                lines = cibil.compare(told[1], told[2], cibil.product(text, self.v.get("loan_type")))
            elif told[0] == "no_history":
                self._save(details={"cibil_score": "no credit history yet"})
                entry = replybank.entry("new_to_credit")
                lines = voice.split_sentences(entry["reply"])[:1] if entry else [UNSURE]
            else:
                self.cibil_asked = self.paused = True
                return " ".join(cibil.requirement_lines(cibil.product(text, self.v.get("loan_type"))) + [cibil.ASK_SCORE_LINE])
            if self.done:
                return " ".join(lines + [ask.INVITE_LINE])
            return edits._then(self, " ".join(lines))

        # --- "abhi zaroorat nahi, agle mahine batana": note when, and let them ask anything else; "no" then ends the call
        later = ask.wants_it_later(text)
        if later and self.asked not in ("phone_confirm", "amount_confirm"):
            self.v["callback_time"], self.v["consent"] = " ".join(text.split())[:80], "yes"
            self._save({"preferred_callback_time": self.v["callback_time"], "consent_to_contact": "yes"})
            try:
                c._run_tool("request_callback", {"note": f"{c.form.get('full_name', '')}: call back later: {self.v['callback_time']}"})
            except Exception:
                pass
            self.paused = self.leaving = True
            return f"{ask.LATER_LINES[later]} {ask.INVITE_LINE}"

        # --- the many ways of asking about ITR, home visit, panchayat patta, cash salary, guarantor, vehicle, RBI, hidden charges, other lenders
        topic = ask.script_topic(text)
        if topic and self.asked not in ("phone_confirm", "amount_confirm") and not (self.asked == "employment" and topic[0] == "cash_salary" and not looks_like_question(text)):
            name, approved, own = topic
            said = [own] if own else []
            if name == "only_id":
                entry = replybank.entry("documents")
                said = [ask.ONLY_ID_LINE] + ([x for x in voice.split_sentences(entry["reply"]) if not x.rstrip().endswith("?")] if entry else [])
            elif name == "late_cibil" and cibil.product(text, self.v.get("loan_type")) != "personal":
                said = cibil.requirement_lines(cibil.product(text, self.v.get("loan_type")))
            elif approved:
                entry = replybank.entry(approved)
                if entry:
                    reply = entry["reply"]
                    if name == "vehicle_share":                       # she is not choosing their vehicle in the middle of the form
                        reply = " ".join(x for x in voice.split_sentences(reply) if not x.rstrip().endswith("?"))
                    said = [reply]
            if name == "cash_salary" and "employment" not in self.v:
                self.v["employment"] = "salaried"
                self._save(details={"employment_type": "salaried"})
                if self.asked == "employment":
                    self.asked = self._next()
            if said:
                self.paused = not self.done
                return " ".join(said + [ask.INVITE_LINE])

        if ask.asks_loan_documents(text) and self.asked not in ("phone_confirm", "amount_confirm"):
            self.paused = not self.done
            return f"{ask.LOAN_DOCS_LINE} {ask.INVITE_LINE}"

        if self.asked in ("loan_type", "loan_amount") and "loan_purpose" not in self.v and not looks_like_question(text) and not parse_loan_type(text) and not parse_amount(text) \
                and re.search(r"\b(?:ke\s+liye|ke\s+lie|mein\s+(?:\w+\s+)?(?:karna|lagana|kharch)|banane|banwane|karwana)\b", low) \
                and not re.fullmatch(r"\W*(?:(?:mujhe|hume|humein)\s+)?(?:business|bijness|bizness)\s+ke\s+li(?:ye|e)(?:\s+chahiye)?\W*", low):      # that names the business loan
            reason = next((word for word, pattern in PURPOSE_PATTERNS if re.search(pattern, low)), "")
            if reason:
                self.v["loan_purpose"] = reason
                self._save(details={"loan_purpose": reason})
                return edits._then(self, edits.NOTED_LINE)

        if self.asked not in ("phone_confirm", "amount_confirm"):
            # --- somebody's phone number: only the company's own contact is given
            if ask.wants_a_number(text):
                self.paused = not self.done
                return f"{ask.CONTACT_LINE} {ask.INVITE_LINE}"
            # --- "ek loan chal raha hai, kuch dikkat to nahi hogi?": the loan is noted AND the worry is answered
            if ask.running_loan_worry(text) and self.asked != "full_name" and not ask.not_running_statement(text):
                self.v["existing_loans"] = "yes"
                details = {"existing_loans": "yes"}
                amount = parse_amount(text, minimum=100)
                if amount and "existing_loan_amount" not in self.v:
                    self.v["existing_loan_amount"] = details["existing_loan_amount"] = amount
                self._save(details=details)
                if self.done:
                    return f"{ask.PROBLEM_LINE} {ask.INVITE_LINE}"
                if "existing_loan_amount" not in self.v and "existing_loan_amount" not in self.skipped:
                    self.asked = "existing_loan_amount"
                return f"{ask.PROBLEM_LINE} {self._question(self.asked)}" if self.asked else f"{ask.PROBLEM_LINE} {ask.INVITE_LINE}"
            # --- "koi problem to nahi hogi na?"
            if ask.asks_any_problem(text):
                self.paused = not self.done
                return f"{ask.PROBLEM_LINE} {ask.INVITE_LINE}"
            # --- "das saal se chal raha hai": how long the work or business has been going
            if self.asked != "work_tenure" and "work_tenure" not in self.v and self.v.get("employment") != "salaried" and not looks_like_question(text) \
                    and re.search(r"\b(?:saal|sal|mahin\w*)\s+se\s+(?:\w+\s+)?chal\s+(?:raha|rahi|rha)\b", low) and not re.search(r"\b(?:loan|emi|kist)\b", low) and parse_duration_years(text) is not None:
                years = parse_duration_years(text)
                self.v["work_tenure"] = f"{round(years * 12)} months" if years < 1 else f"{years:g} years"
                self._save(details={"business_vintage": self.v["work_tenure"]})
                return edits._then(self, edits.NOTED_LINE)
            # --- "aapne mera naam kya save kiya?", "maine kitna loan bataya, bhool gaye?"
            noted = ask.recall(text, self.v, devanagari_name(self.call.form.get("full_name") or self.v.get("full_name") or ""), self.phone_pending or "")
            if noted:
                self.paused = not self.done
                return " ".join(noted + [ask.INVITE_LINE])
            # --- "bataya to sahi maine aapko abhi": say it is noted; ask only what is still missing
            if ask.says_already_told(text) and any(k in self.v for k in ("loan_amount", "loan_purpose", "phone", "monthly_income")):
                if self.done or self.asked is None:
                    self.paused = not self.done
                    return f"{ask.ALREADY_LINE} {ask.INVITE_LINE}"
                return edits._then(self, ask.ALREADY_LINE)
            # --- the confirmed number said once more is not checked again
            said_digits = digits_from_speech(text)
            if self.v.get("phone") and len(said_digits) >= 10 and said_digits[-10:] == str(self.v["phone"])[-10:] and "phone" in c.confirmed:
                self.paused = not self.done
                return f"{ask.SAME_NUMBER_LINE} {ask.INVITE_LINE}"
            # --- the reason for the loan said again, after it was noted
            if self.v.get("loan_purpose") and self.asked not in ("loan_purpose", "city", "full_name") and ask.simple_purpose(text) and re.search(r"\b(?:le\s+rah\w*|liye|isliye|kaam\s+hai)\b", low) \
                    and not parse_employment(text, "employment" if self.asked == "employment" else None):
                return edits._then(self, edits.NOTED_LINE)
            # --- "aap puch lo, main bata deti hoon"
            if not self.done and ask.asks_ask_me(text):
                self.paused = False
                if self.asked is None:
                    self.asked = self._next()
                return edits._then(self, ask.ASK_ME_LINE)
            # --- "loan ke baare mein discussion karna hai" in the middle of the form: yes, and carry on (the loan-type question has its own path)
            if not self.done and self.asked not in (None, "full_name", "loan_type", "amount_confirm", "phone_confirm") and ask.wants_loan_talk(text) and not parse_loan_type(text):
                self.paused = False
                return edits._then(self, intents.HELP_LINE)
            # --- "mera personal kaam hai" is the reason for the loan, not a question about the personal loan
            purpose = ask.simple_purpose(text) if self.asked in ("loan_purpose", "loan_type", "loan_amount") and "loan_purpose" not in self.v and not parse_loan_type(text.lower().replace("personal kaam", "").replace("personally", "")) \
                and not any(re.search(p, low) for _w, p in PURPOSE_PATTERNS if _w != "personal use") and (self.asked == "loan_purpose" or re.search(r"\b(?:kaam|zaroorat|zarurat|jarurat)\b", low)) else ""
            if purpose:
                self.v["loan_purpose"] = purpose
                self._save(details={"loan_purpose": purpose})
                self.paused = False
                if self.asked == "loan_purpose":
                    self.asked = self._next()
                return edits._then(self, edits.NOTED_LINE)
            # --- "abhi to internship hi hai": ask for the stipend, once
            if self.asked == "monthly_income" and not self.intern_asked and re.search(r"\b(?:intern\w*|trainee|apprentice\w*)\b", low) and not parse_amount(text, minimum=100):
                self.intern_asked = True
                self._save(details={"work_note": "internship"})
                return ask.INTERN_LINE
        # --- "dihaadi sau rupaye din ki": a day's earning is not saved as a month's; the month's total is asked once
        if self.asked == "monthly_income" and not getattr(self, "daily_asked", False) and re.search(r"\b(?:din\s+k[ai]|roz\s+k[ai]|per\s+day|rozana)\b", low) and (parse_amount(text, minimum=50) or re.search(r"\b(?:sau|rupa?[iy]e?|rupye|kama\w*|dih?aa?di|tih?aa?di)\b", low)):
            self.daily_asked = True
            return DAILY_LINE
        # --- "mera paanch lakh ka loan chal raha hai, to kya naya milega?": noted now, so it is not asked later
        if self.v.get("existing_loans") is None and self.asked not in ("full_name", "existing_loans", "existing_loan_amount", "existing_emi", "phone", "phone_confirm", "amount_confirm") \
                and looks_like_question(text) and re.search(r"\b(?:mera|meri|ek|abhi)\b.{0,60}\b(?:loan|emi)\b.{0,25}\bchal\s+(?:raha|rahi|rha|rhi)\b", low) and not ask.not_running_statement(text) \
                and not re.search(r"\b(?:nahi|nahin|nai)\s+(?:\w+\s+)?chal", low):
            self.v["existing_loans"] = "yes"
            details = {"existing_loans": "yes"}
            part = next((p for p in re.split(r"[.?!]", low) if "chal" in p), "")
            amount = parse_amount(part, minimum=100)
            if amount:
                self.v["existing_loan_amount"] = details["existing_loan_amount"] = amount
            self._save(details=details)
            self.note_first = edits.RUNNING_LINE

        wanted_kind = parse_loan_type(text) if "loan_type" not in self.v and re.search(r"\b(?:chahiye|chaahiye|chahie|lena)\b", low) else None
        if wanted_kind and self.asked == "loan_type" and re.search(r"\bprocess\b", low) and re.search(r"\b(?:document\w*|kagaz\w*|kaagaz\w*|papers?)\b", low):
            self.v["loan_type"] = wanted_kind
            self._save(details={"loan_type": wanted_kind})
            self._sync_reason()
            self.asked = self._next()
            said = []
            for name, first_only in (("how_apply", True), ("documents", False)):
                entry = replybank.entry(name)
                if entry:
                    parts = [x for x in voice.split_sentences(entry["reply"]) if not x.rstrip().endswith("?")]
                    said += parts[:1] if first_only else parts
            self.paused = True
            return " ".join(said + [ask.INVITE_LINE])

        # --- any loan by name: "do you give it?", "tell me about it" are answered; "I want it" is noted, also when said again
        talk = None if self.asked in ("phone_confirm", "amount_confirm") or self.maybe_type or ask.want_or_running(text) else ask.loan_talk(text, self.asked)
        if talk:
            what, kind = talk
            name, saved, approved, own, detail = ask.LOANS[kind]
            about = [own] if own else []
            entry = replybank.entry(approved) if approved else None
            if entry:
                about += [x for x in voice.split_sentences(entry["reply"]) if not x.rstrip().endswith("?")]
            if what == "ask" and about and kind != "term":
                self.paused = not self.done
                return " ".join(about + [ask.INVITE_LINE])
            if what == "want":
                if not saved:                                          # not for this customer, or not on the list
                    self.paused = not self.done
                    return " ".join(about + [ask.INVITE_LINE])
                again = self.v.get("loan_type") == saved
                self.v["loan_type"] = saved
                self._save(details={"loan_type": saved})
                self._sync_reason()
                if self.asked == "loan_type":
                    self.asked = self._next()
                return edits._then(self, " ".join(x for x in (ask.noted_line(kind, again), "" if again else detail) if x))

        # --- "business loan ke liye kya chahiye?", "construction loan mein salary kitni honi chahiye?": from the website's eligibility rules
        said_number = self.asked in ("phone", "phone_confirm") and len(digits_from_speech(text)) >= 4
        rules = eligibility.answer(text, self.v.get("loan_type")) if self.asked != "amount_confirm" and not said_number else None
        if rules:
            self.paused = not self.done
            return " ".join(rules + [ask.INVITE_LINE])

        # --- "aapne suna nahi? maine bola mera business hai"
        if "employment" not in self.v and self.asked not in ("full_name", "phone", "phone_confirm", "amount_confirm") and ask.says_business(text):
            self.v["employment"] = "self-employed"
            self._save(details={"employment_type": "self-employed"})
            return edits._then(self, ask.HEARD_BUSINESS_LINE)

        # --- head office address (with another branch if they name one), and when the office is open
        if self.asked not in ("phone_confirm", "amount_confirm"):
            timing = ask.visit_lines(text, self.asked)
            if ask.wants_head_office(text):
                entry = replybank.entry("office_address")
                said = [entry["reply"]] if entry else []
                rest = re.sub(r"\b(?:head|had|hed|main|corporate)\s*(?:office|ofis)\b|\bjaipur\b", " ", low)
                other = branches.find_place(rest) or (branches.match_among(rest, branches.load(), strict=True) or None)
                if other:
                    found = (other[1] or other[2]) if isinstance(other, list) and len(other) == 3 and isinstance(other[0], str) else other
                    said += [branches.one_branch(b) for b in found[:2]]
                self.paused = not self.done
                return " ".join(said + timing + [ask.INVITE_LINE])
            if timing:
                self.paused = not self.done
                return " ".join(timing + [ask.INVITE_LINE])

        # --- "mera business Jaipur mein nahi hai, main Jaipur mein rehti hoon, business Bhilwara mein hai"
        if ask.corrects_place(text, self.v.get("business_city")) and self.asked not in ("phone_confirm", "amount_confirm"):
            business, home = ask.places_said(text)
            business = business or ask.business_place(text)
            self.v["business_city"] = business
            details = {"business_city": business}
            if home:
                self.v["city"] = details["city"] = home
            self._save(details=details)
            self.branch_memory["home"] = business
            return edits._then(self, ask.BUSINESS_LINE.format(place=business))

        # --- "mujhe business loan chal rahi hai" to "which loan?": ask which of the two is meant
        if self.asked == "loan_type" and self.maybe_type is None and ask.want_or_running(text):
            self.maybe_type = parse_loan_type(text) or ""
            if self.maybe_type is not None:
                return ask.WANT_OR_RUNNING_LINE
        if self.asked == "loan_type" and self.maybe_type and re.search(r"\b(?:naya|nayaa|new|chahiye|chaahiye|chahie|lena)\b", low) \
                and not parse_loan_type(text) and not re.search(r"\bchal|\bpehle|\bpahle|\bnahi\b", low):
            self.v["loan_type"], self.maybe_type = self.maybe_type, ""
            self._save(details={"loan_type": self.v["loan_type"]})
            self._sync_reason()
            return edits._then(self, "जी, नोट कर लिया।")

        if self.asked == "loan_type" and self.maybe_type and re.search(r"\b(?:chal|pehle|pahle|already|purana)", low) and not re.search(r"\b(?:nahi|nahin|chahiye|chahie|naya)\b", low):
            self.maybe_type = ""                                        # it is the running one
            self.v["existing_loans"] = "yes"
            self._save(details={"existing_loans": "yes"})
            self.asked = "existing_loan_amount"
            return f"{edits.RUNNING_LINE} {self._question('existing_loan_amount')}"

        if ask.not_running_statement(text) and self.v.get("existing_loans") is None and not self.done \
                and self.asked not in ("full_name", "existing_loans", "existing_loan_amount", "existing_emi", "phone", "phone_confirm", "amount_confirm") \
                and ("loan_type" in self.v or not parse_loan_type(text)) and not parse_amount(text) and not ask.keeps_call(text):
            self.v["existing_loans"] = "no"
            self._save(details={"existing_loans": "no"})
            return edits._then(self, edits.NO_RUNNING_LINE)

        # --- "process kya hoga?" / "business ek sheher mein, rehti doosre mein: koi dikkat?"
        two = ask.asks_two_cities(text)
        if (two or ask.asks_process(text)) and self.asked not in ("phone_confirm", "amount_confirm"):
            said = []
            business, home = ask.places_said(text)
            if business:
                self.v["business_city"] = business
                self._save(details={"business_city": business})
                self.branch_memory["home"] = business
                said.append(ask.BUSINESS_LINE.format(place=business))
            if home and "city" not in self.v:
                self.v["city"] = home
                self._save(details={"city": home})
            if two:
                said.append(ask.TWO_CITIES_LINE)
            if ask.asks_process(text):
                entry = replybank.entry("how_apply")
                if entry:
                    said.append(voice.split_sentences(entry["reply"])[0])
            self.paused = not self.done
            return " ".join(said + [ask.INVITE_LINE])

        # --- "company kis cheez ki hai, kisne banai?" and "mujhe kisi insaan se baat karni hai"
        if self.asked not in ("phone_confirm", "amount_confirm"):
            asked_about = ask.company_questions(text)
            person = ask.wants_person(text)
            if asked_about or person:
                said = []
                if "about" in asked_about:
                    entry = replybank.entry("company_about")
                    if entry:
                        said.append(entry["reply"])
                if "owner" in asked_about:
                    said.append(ask.local_fact("owner") or UNSURE)
                if person:
                    said.append(ask.CONTACT_LINE)
                    self._save(details={"wants_to_talk_to": "a person"})
                if said:
                    self.paused = not self.done
                    return " ".join(said + [ask.INVITE_LINE])

        # --- "aap kaun ho, call kyun kiya, AI ho ya telecaller?": every one of these is answered, then she waits
        who = edits.identity(text) if not ask.asks_emi_amount(text) and not re.search(r"\b(?:mera|my)\s+(?:poora\s+|pura\s+)?(?:naam|name)\s+[a-z]{3,}\s+(?:hai|singh|kumar)", low) else []
        if who:
            if intents.has(intents.WHY, " " + low + " ") and not self.done:
                who.append(intents.WHY_LINE)                            # "main kyun bataun?"
            self.paused = not self.done
            return " ".join(who + [ask.INVITE_LINE])

        # --- "paanch lakh nahi, teen lakh chahiye": anything already noted can be changed at any time
        changed = edits.apply(self, text)
        if changed is not None:
            return changed

        # --- what the customer means when the answer is not the value asked for (refuses, does not know, not interested, busy ...)
        meant = self._meant(text)
        if meant is not None:
            return meant

        # --- "is there a branch in my city / state?": answered from the company's branch list
        branch_at_phone = self.asked == "phone" and re.search(branches.BRANCH_WORDS, low) and len(digits_from_speech(text)) < 4       # a branch question, not the number
        if self.asked not in ("phone", "phone_confirm", "amount_confirm") or branch_at_phone:
            self.branch_memory["step"] = self.asked
            found = branches.answer(text, self.branch_memory)
            if found:
                reply, ends_with_question = found
                if branch_at_phone:
                    self.phone_buf = ""
                if ends_with_question or self.done or self.asked not in QUESTIONS and self.asked != "work_tenure":
                    return reply
                self.paused = True                                     # they are asking: no form question on top
                return reply + " " + ask.INVITE_LINE

        # --- phone read-back answer
        if self.asked == "phone_confirm" and self.phone_pending:
            yn = yes_no(text)
            wrong = re.search(r"\b(?:galat|wrong|badal\w*|incorrect)\b|\bsahi\s+(?:nahi|nahin|nai)\b|\b(?:nahi|nahin|nai)\s+sahi\b|\bnot\s+(?:right|correct)\b", low) is not None \
                or yn == "no" and len(_words(low)) <= 4
            sure = not wrong and re.search(r"\b(?:sahi\s+hai|sahi\s+h|correct|theek\s+hai|thik\s+hai|right\s+hai)\b", low) is not None
            later = re.search(r"\btime\s+nahi\b|\bbusy\b|\bkaam\s+kar\s+rah\w*|\bbaad\s+(?:mein|me|m)\b|\b(?:kal|parso\w*|shaam|subah|baje)\b.{0,40}\b(?:call|phone|baat)\b|\b(?:call|phone)\b.{0,40}\b(?:kal|parso\w*|shaam|subah|baje|isi\s+time)\b", low) is not None
            if later and not wrong and not digits_from_speech(text):
                number, self.phone_pending, self.asked = self.phone_pending, None, None
                self.v["phone"] = number
                if sure or yn == "yes":
                    self._save(confirmed=["phone"])
                    first = "धन्यवाद, नंबर कन्फ़र्म हो गया।"
                else:
                    self._save(details={"phone_not_confirmed": "yes"})
                    first = ask.PHONE_KEPT_LINE
                self.v["callback_time"], self.v["consent"] = " ".join(text.split())[:80], "yes"
                self._save({"preferred_callback_time": self.v["callback_time"], "consent_to_contact": "yes"})
                try:
                    c._run_tool("request_callback", {"note": f"{c.form.get('full_name', '')}: call back: {self.v['callback_time']}"})
                except Exception:
                    pass
                when = "कल इसी समय" if re.search(r"\bisi\s+(?:time|samay|waqt|vakt)\b", low) and re.search(r"\bkal\b", low) else speak_time(text)
                self.paused = self.leaving = True
                said = f"ठीक है जी, टीम आपको {when} कॉल करेगी।" if when else "ठीक है जी, मैंने नोट कर लिया, टीम आपको उसी समय कॉल करेगी।"
                return f"{first} {said} {ask.INVITE_LINE}"
            if sure or yn == "yes" and not wrong:
                self._save(confirmed=["phone"])
                self.v["phone"] = self.phone_pending
                self.phone_pending, self.asked = None, None
                ack = "धन्यवाद, नंबर कन्फ़र्म हो गया।"
                if re.search(branches.BRANCH_WORDS, low):
                    self.branch_memory["step"] = None
                    found = branches.answer(text, self.branch_memory)
                    if found:
                        self.asked = self._next()
                        if found[1] or self.asked is None:
                            return ack + " " + found[0]
                        self.paused = True
                        return " ".join([ack, found[0], ask.INVITE_LINE])
            elif wrong:
                c.form.pop("phone", None)
                c.confirmed.discard("phone")
                self.phone_pending, self.asked = None, "phone"
                return "ठीक है जी, कोई बात नहीं। कृपया अपना मोबाइल नंबर एक बार फिर, धीरे-धीरे बोलिए।"
            # anything else: treat as a new utterance below, keep waiting for the confirmation
            elif not (set(_words(low)) & {"nau", "do", "teen", "char"} or re.search(r"\d{5,}", low)):
                pass

        # --- big-amount read-back answer
        if self.asked == "amount_confirm":
            yn = yes_no(text)
            if yn == "no":
                self.v.pop("loan_amount", None)
                (c.form.get("details") or {}).pop("loan_amount", None)
                self.asked = "loan_amount"
                return "ठीक है जी, कोई बात नहीं। आप रकम एक बार फिर बोलिए, जैसे पाँच लाख।"
            self.asked = None
            if yn == "yes":
                ack = "ठीक है, रकम पक्की कर दी।"
                if re.search(branches.BRANCH_WORDS, low):
                    self.branch_memory["step"] = None
                    found = branches.answer(text, self.branch_memory)
                    if found:
                        self.asked = self._next()
                        if found[1] or self.asked is None:
                            return ack + " " + found[0]
                        self.paused = True
                        return " ".join([ack, found[0], ask.INVITE_LINE])

        # --- approved reply for a question or special request
        about_money = bool(re.search(r"\b(?:cibil|sibil|civil|score|loan|lone|interest|byaaj|byaj|emi|document|kagaz|fee|charge|branch)\b", low))      # "CIBIL 700 se kam hai, loan milega?" is a question
        question_here = looks_like_question(text) and not (self.asked in ("callback_time", "phone", "phone_confirm", "consent", "existing_loans") and answerish(text) and not (asks_something(text) and about_money))      # a real question, not the answer to the form question
        raw_bank = (replybank.match_hybrid(text) if question_here and not (parse_amount(text) and "?" not in text) else replybank.match(text))
        self._off_hit = any(m["id"] == "off_topic" and m["score"] >= 0.7 for m in raw_bank)
        bank = [m for m in raw_bank if m["score"] >= (0.45 if m["id"] in ("more_to_discuss", "small_talk") else 0.5 if m["entry"].get("require") else 0.6) and m["id"] not in SKIP_IDS]
        bank = [m for m in bank if m["score"] >= 0.75 or m["entry"].get("require") or m["id"] in ("more_to_discuss", "small_talk", "stop_calling", "not_interested", "not_understood")
                or ask.shares_topic(text, m["entry"])]
        # real calls: a plain statement ("main sirvi se baat kar raha hoon", "thik hai sir") must not be taken as a question about Ria herself
        bank = [m for m in bank if question_here or m["id"] not in ("her_name", "what_is_ai", "what_doing", "her_experience", "small_talk", "are_you_robot", "who_are_you") or m["score"] >= 0.85]
        if is_ack_only(text):
            bank = []
        _ident = {"her_name", "what_is_ai", "what_doing", "who_are_you", "her_experience", "small_talk", "are_you_robot"}      # one "about me" answer per turn is enough
        _seen = False
        _keep = []
        for m in bank:
            if m["id"] in _ident:
                if _seen:
                    continue
                _seen = True
            _keep.append(m)
        bank = _keep
        bank = [m for m in bank if m["id"] not in LEGACY_IDS or m["score"] >= 0.72]
        # "call me in half an hour" must never be mistaken for "do not call me": stopping needs an explicit refusal word
        strong = re.search(r"\b(mat|band|stop|dnd|do\s+not|don't|dont|not\s+interested|nahin\s+chahiye|nahi\s+chahiye|nhi\s+chahiye)\b", low)
        if self.asked in ("callback_time", "consent") and not re.search(r"\b(mat|stop|dnd|do\s+not|don't|dont|not\s+interested|band)\b", low):
            strong = None
        if not strong or ask.answers_running_loan(text, self.asked):
            bank = [m for m in bank if m["id"] not in ("stop_calling", "not_interested")]
        if self.asked == "city" and not asks_something(text):
            bank = []                                                   # at the city step the caller names a place
        if self.asked in ("callback_time", "phone", "phone_confirm", "consent", "existing_loans") and not strong and not question_here:
            bank = []                                                   # in these steps the caller's words are the answer, unless they clearly ask something
        if self.open_talk:
            bank = [m for m in bank if m["id"] != "not_interested"]
        forced = None
        if ask.asks_emi_amount(text) and not (self.asked == "existing_emi" and parse_amount(text, minimum=100) and not asks_something(text)):
            forced = ["emi_amount"]                                     # "meri EMI kya banegi" is not the due-date question
        elif ask.asks_all_loans(text):
            forced = ["products_offered"]
        if forced:
            extra = [m for m in bank if m["id"] not in forced + ["emi_due_date", "emi_amount", "company_about", "how_much_loan", "loan_amount_ask", "what_is_emi", "reduce_emi", "interest_rate"] and m["id"] not in _ident
                     and m["id"] not in LEGACY_IDS and m["id"] not in ("stop_calling", "not_interested")]
            entry = replybank.entry(forced[0])
            if entry and forced == ["emi_amount"]:
                entry = dict(entry, reply=ask.EMI_LINE)
            if entry:
                bank = [{"id": forced[0], "score": 1.0, "entry": entry}] + (extra[:1] if forced == ["emi_amount"] and re.search(r"\b(?:interest|byaaj|byaj|rate)\b", low) else [])
                question_here = True
        # "company mein bhains par loan milta hai?": the company introduction does not answer it, and nothing is approved for that thing
        if not forced and any(m["id"] == "company_about" for m in bank) and ask.asks_loan_on_a_thing(text) and not ask.topic_of(text)[0]:
            bank = [{"id": "no_approved_answer", "score": 1.0, "entry": {"reply": UNSURE}}]
            forced = ["no_approved_answer"]
            question_here = True
        hit, key = (False, None) if forced else ask.topic_of(text)
        if hit:
            entry = {"reply": ask.WEBSITE_LINE} if key == "website" else replybank.entry(key) if key else {"reply": UNSURE}
            if key == "emi_amount" and entry:
                entry = dict(entry, reply=ask.EMI_LINE)
            if key == "how_apply" and entry:                                  # mid-call she already has the name
                entry = dict(entry, reply=voice.split_sentences(entry["reply"])[0])
            if entry:
                forced = [key or "no_approved_answer"]                       # "payment_info": not the id that hands over to the old assistant
                bank = [{"id": "payment_info" if key == "payment_how" else forced[0], "score": 1.0, "entry": entry}]
                question_here = True
        if any(m["id"] in ("low_cibil", "cibil_required") for m in bank) and cibil.product(text, self.v.get("loan_type")) != "personal":
            figure = " ".join(cibil.requirement_lines(cibil.product(text, self.v.get("loan_type"))))
            bank = [dict(m, entry=dict(m["entry"], reply=figure)) if m["id"] in ("low_cibil", "cibil_required") else m for m in bank]
        if ask.not_running_statement(text) and not forced:
            bank = [m for m in bank if m["id"] in ("stop_calling", "not_interested")]
            question_here = False
        ids = [m["id"] for m in bank]
        if "stop_calling" in ids or "not_interested" in ids:
            entry = next(m for m in bank if m["id"] in ("stop_calling", "not_interested"))["entry"]
            if entry["id"] == "stop_calling":
                self._save({"consent_to_contact": "no"})
                try:
                    c._run_tool("request_callback", {"note": "DO NOT CALL: caller asked to stop calling"})
                except Exception:
                    pass
            c.finished = True
            return entry["reply"]

        # --- extraction: only when the value is clearly present or the question asked for it
        asked = self.asked
        core, details = {}, {}
        # "hmm", "haan", "na", "ok": an acknowledgement or a yes/no, never a name, a city, a purpose or a time
        trivial = is_ack_only(text) or (len(_words(text)) <= 2 and (bool(yes_no(text)) or all(w in FILLER_WORDS for w in _words(text))))
        # the name is asked for in the greeting: always try it until captured
        just_a_name = asked == "full_name" and bool(set(_name_tokens(text.lower())) - ACK_WORDS - set(FILLER_WORDS) - {"hmm", "hm", "hello", "arre", "are"})      # "Pooja ji"
        if "full_name" not in self.v and (not trivial or just_a_name):
            n = parse_name(text, strict=(asked == "full_name" and not bank))
            if n is None and re.search(r"[ऀ-ॿ]", text) and asked == "full_name":
                n = self._llm_name(text)
            if n and not loan_word_not_name(text):
                core["full_name"] = n
                captured.append("full_name")
        for lt, pat in LOAN_WORDS:
            if re.search(pat, low):
                if "loan_type" not in self.v or asked == "loan_type":
                    details["loan_type"] = lt
                    captured.append("loan_type")
                break
        else:
            if asked == "loan_type" and re.search(r"salar|सैलरी", low):          # one word: "salary"
                details["loan_type"] = "salary"
                captured.append("loan_type")
            elif asked == "loan_type" and ask.business_loan_heard(text):
                details["loan_type"] = "business"
                captured.append("loan_type")
            elif asked == "loan_type":
                import difflib

                known = {"personal": "personal", "parsanal": "personal", "payday": "payday", "pede": "payday", "salary": "salary", "saalari": "salary", "sailri": "salary", "salri": "salary",
                         "chalie": "salary", "chalari": "salary", "chaleri": "salary", "chalary": "salary", "saturday": "salary", "satarday": "salary", "sataday": "salary", "salaary": "salary",
                         "persnal": "personal", "pursonal": "personal", "pesonal": "personal", "peyday": "payday", "pedey": "payday", "pethe": "payday", "pedhe": "payday", "pethey": "payday", "pidhi": "payday", "pidhe": "payday", "piddi": "payday"}
                fuzzy_ok = not looks_like_question(text) and len(_words(text)) <= 4
                for w in (re.findall(r"[a-z]{4,}", low) if fuzzy_ok else []):
                    hit = [w] if w in known else difflib.get_close_matches(w, [k for k in known if k not in ("chalie",)], n=1, cutoff=0.68)          # "chalary" ~ "salary"
                    if hit:
                        details["loan_type"] = known[hit[0]]
                        captured.append("loan_type")
                        break
        income_re = r"salary|income|kamat|kamai|tankhw|mahin|monthly|महीने|सैलरी|कमाई"
        loan_re = r"loan|lakh|laakh|hazaar|rupe|rs\b|chahiye|chahie|paisa|paise|लोन"
        for clause in re.split(r"\.(?!\d)|[;!?]|\b(?:aur|and|but|lekin|par)\b", text):
            amt = None if asked in ("existing_emi", "existing_loan_amount") else parse_amount(clause)
            if not amt:
                continue
            plain = re.sub(r"salary\s+(?:loan|advance)|advance\s+salary|सैलरी\s+लोन", " ", clause.lower())     # "salary loan" is a product, not income
            if re.search(income_re, plain) or asked == "monthly_income":
                target = "monthly_income"
            elif asked == "loan_amount" or re.search(loan_re, plain):
                target = "loan_amount"
            else:
                continue
            if target not in self.v or asked == target:
                details[target] = amt
                captured.append(target)
        emp = parse_employment(text, asked) if not asks_something(text) and (asked == "employment" or ("employment" not in self.v and asked not in ("loan_purpose", "loan_type", "loan_amount", "full_name"))) else None
        if emp and ("employment" not in self.v or asked == "employment"):
            details["employment_type"] = emp
            captured.append("employment")
        business_at = ask.business_place(text) if not forced else ""
        lives_at = ask.places_said(text)[1] if business_at else ""
        if lives_at and "city" not in self.v:
            details["city"] = lives_at
            captured.append("city")
        if business_at and self.v.get("business_city") != business_at:
            details["business_city"] = business_at
            captured.append("business_city")
            self.branch_memory["home"] = business_at
        city = parse_city(text, fuzzy=(asked == "city")) if not asks_something(text) and not (business_at and asked != "city") else None
        if city and ("city" not in self.v or asked == "city"):
            details["city"] = city
            captured.append("city")
        elif asked == "city" and not city and not trivial and not re.search(r"\bchal\w*\s+(?:raha|rahi|rha|rhi|hai)\b|\bloan\b|\bemi\b", low) and 0 < len(re.findall(r"[a-z]+", low)) <= 6 and clean_place(low) and not bank and not looks_like_question(text) and not domain_like(text):
            details["city"] = clean_place(low) or " ".join(re.findall(r"[a-z]+", low)).title()
            captured.append("city")
        if asked == "city" and captured == ["city"] and not self.state_asked and branches.find_state(details["city"].lower().replace("aa", "a")) and not branches.find_place(details["city"].lower()) \
                and not re.search(r"delhi|dilli", details["city"], re.I):
            self.state_asked = True
            return ask.TOWN_LINE
        if asked == "loan_purpose" and text and not asks_something(text) and not ask.about_place(text):
            low_p = low
            canon = None
            for word, pat in PURPOSE_PATTERNS:
                if re.search(pat, low_p):
                    canon = word
                    break
            words_p = _words(text)
            filler = {"main", "mujhe", "hoon", "raha", "rahi", "baat", "kar", "na", "hai", "to", "isse", "aap", "kya", "nahi", "haan", "ji", "ok", "abhi", "yeh", "ye", "woh", "mera", "meri", "mere", "se", "ko", "ka", "ki", "ke"}
            if canon is None and not bank:
                if yes_no(text) == "no" and len(words_p) <= 3:
                    canon = "not shared"
                elif not trivial and not asks_something(text) and re.fullmatch(r"[a-z ]{3,40}", re.sub(r"[^a-z ]", " ", low_p).strip() or "-") and len(words_p) <= 4 and not (set(words_p) & filler):
                    canon = re.sub(r"[^a-z ]", " ", low_p).strip()[:40]          # a short noun phrase such as "car repair"; never a whole sentence
                elif not trivial and len(words_p) <= 6 and not looks_like_question(text):                  # "personal kaam se", "ghar ke liye": keep the meaningful words
                    drop = filler | {"do", "dena", "kardo", "dijiye", "dekho", "bol", "bolo", "rahi", "raha", "sun", "suno", "poocha", "pucha", "sawal", "sawaal", "jawab", "galat", "aapko", "aapke", "kuch", "aur", "matlab", "wala", "wali", "jaise",
                                "kaam", "liye", "lie", "hain", "kar", "karna", "chahiye", "chahie", "lena", "leni", "liya", "pata", "pta", "samajh", "bolna", "bata", "batao", "karta", "karti", "job", "business"}
                    rem = [w for w in re.findall(r"[a-z]+", low_p) if w not in drop]
                    if 1 <= len(rem) <= 3 and not (set(rem) & {"loan", "lakh", "laakh", "hazaar", "rupe", "rupees"}):
                        canon = " ".join(rem)[:40]
                        if canon == "personal":
                            canon = "personal use"
            if canon:
                details["loan_purpose"] = canon
                captured.append("loan_purpose")
        if asked == "work_tenure" and text:
            yrs = parse_duration_years(text)
            if yrs is not None:
                label = "business_vintage" if self.v.get("employment") == "self-employed" else "time_with_current_employer"
                details[label] = (f"{round(yrs * 12)} months" if yrs < 1 else f"{yrs:g} years")
                captured.append("work_tenure")
        if asked == "existing_loan_amount" and text and not question_here:
            total, monthly = edits.running_amounts(text, asked)
            several = ask.several_amounts(text)
            if several and not re.search(r"\b(?:emi|kist)\b", low):          # "ek das lakh ka aur ek bees lakh ka": added up
                total, monthly = sum(several), None
                details["existing_loan_count"] = len(several)
                self.note_first = f"जी, {len(several)} लोन मिलाकर {total} रुपये नोट कर लिए।"
            if total:
                details["existing_loan_amount"] = total
                captured.append("existing_loan_amount")
            if monthly:                                                   # "teen lakh ka hai, aath hazaar EMI": both at once
                details["existing_emi"] = monthly
                captured.append("existing_emi")
            nothing = bool(re.fullmatch(r"[0 ,.]+", text.strip())) or bool(set(_words(text)) & {"zero", "shunya", "shoony"}) or (yes_no(text) == "no" and len(_words(text)) <= 2)
            if not (total or monthly) and (nothing or re.search(edits._NOT_RUNNING, low)):
                details["existing_loans"], details["existing_emi"] = "no", 0          # "0 0", "nahi": the earlier "yes" was a mistake
                captured += ["existing_loans", "existing_emi"]
        if asked == "existing_emi" and text:
            emi = parse_amount(text, minimum=100)
            w_ = set(_words(text))
            zero = bool(re.fullmatch(r"[0 ,.]+", text.strip())) or bool(w_ & {"zero", "shunya", "shoony"})
            if emi:
                details["existing_emi"] = emi
                captured.append("existing_emi")
            elif zero or yes_no(text) == "no":                              # "no loan is running": the earlier "yes" was a mistake
                details["existing_emi"] = 0
                details["existing_loans"] = "no"
                captured.append("existing_emi")
            elif yes_no(text) == "no" and len(_words(text)) <= 2:
                details["existing_emi"] = 0
                captured.append("existing_emi")
        eligibility_question = (question_here and bool(re.search(r"mil(?:ega|egi|si)\b|mil\s+(?:sakta|jayega|jaega)|chahiye\b|chaahiye\b", low))
                                and not re.match(r"\s*(?:ji\s+)?(?:haan|han|ha|nahi|nahin|no|yes)\b", low))      # "haan chal raha hai, naya milega?" still counts
        if asked == "existing_loans" and not eligibility_question and not (ask.wants_telling(text) and not re.search(r"\bchal\b|\bchalu\b", low)):
            yn = yes_no(text)
            w_ = set(_words(text))
            if yn is None and "koi" not in w_ and (w_ & {"ek", "do", "teen", "car", "bike", "home", "personal", "gold", "credit", "card", "dho", "dhoy", "tran", "traan", "one", "two", "three", "running", "ongoing", "chalu", "active"} or {"chal", "raha"} <= w_ or {"chal", "rahi"} <= w_):
                yn = "yes"
            if re.search(edits._RUNNING, low) and not re.search(edits._NOT_RUNNING, low) and not question_here:
                yn = "yes"                                        # "maine galat bola tha, ek loan chal raha hai": that "galat" is not a "no"
            if yn:
                details["existing_loans"] = yn
                captured.append("existing_loans")
            if yn == "yes":
                total, monthly = edits.running_amounts(text, asked)
                for key, value in (("existing_loan_amount", total), ("existing_emi", monthly)):
                    if value:
                        details[key] = value
                        captured.append(key)
        digits = digits_from_speech(text)
        if asked == "phone_confirm" and len(digits) >= 10:
            self.phone_pending = digits[-10:]
            if forms.clean("phone", self.phone_pending)[0]:
                core["phone"] = self.phone_pending
                captured.append("phone")
        elif (asked == "phone" and not (len(digits) < 8 and re.search(r"\b(?:cibil|sibil|civil|score|loan|lone|lakh|laakh|hazaar|rupe|rupaye|saal|year|interest|byaaj|emi|percent)\b", low))) or (len(digits) >= 10 and digits[-10] in "6789" and digits[-10:-5] != digits[-5:]):
            buf = (self.phone_buf if asked == "phone" else "") + digits
            restart = bool(re.search(r"\b(galat|wrong|dobara|again|restart|phir\s*se|naya|naye|shuru|(?:starting|start|suru|shuru)\s+se)\b", low))
            if asked == "phone" and restart and not digits:                # "main starting se bata raha hoon": begin again
                self.phone_buf = ""
                return "ठीक है जी, कोई बात नहीं। कृपया अपना मोबाइल नंबर एक बार फिर, धीरे-धीरे बोलिए।"
            if asked == "phone" and digits and restart:
                buf = digits                                              # the caller starts the number again
            if len(buf) >= 10:
                self.phone_buf = ""
                self.phone_pending = buf[-10:]
                if forms.clean("phone", self.phone_pending)[0]:
                    core["phone"] = self.phone_pending
                    captured.append("phone")
                else:
                    return "यह नंबर सही नहीं लग रहा, मोबाइल नंबर छह, सात, आठ या नौ से शुरू होता है। कृपया नंबर दोबारा बोलिए।"
            elif asked == "phone" and digits:
                self.phone_buf = buf                                      # keep what was said: the caller may be mid-number
                return f"अभी तक {len(buf)} अंक मिले हैं, बाकी के अंक भी बता दीजिए।"
        when_said = speak_time(text)
        if asked not in ("callback_time", "phone", "phone_confirm") and when_said and (re.search(r"call|phone|baat|karwa\s*(?:lena|dena|dijiye)|karva\s*(?:lena|dena)|kara\s*(?:lena|dena)", low) or self._cb_wanted) and ("callback_time" not in self.v or self.done) and (not looks_like_question(text) or asked == "consent" and "?" not in text and yes_no(text) != "no"):
            core["preferred_callback_time"] = " ".join(text.split())[:80]
            core["consent_to_contact"] = "yes"
            captured += ["callback_time", "consent"]
        if asked == "consent" and "consent" not in captured and not re.search(r"\bna\s*\?\s*$", low) and not (bank and question_here) and not ask.first_tell_me(text) and not ask.wants_telling(text):
            yn = yes_no(text)
            if yn:
                core["consent_to_contact"] = yn
                captured.append("consent")
        if asked == "callback_time" and text and not bank and (speak_time(text) or not looks_like_question(text) and not ask.wants_telling(text) and not re.search(r"\b(?:address|pata|pin\s*code|pincode|branch\w*)\b", low)):
            core["preferred_callback_time"] = "any time" if trivial else re.sub(r"\s+", " ", text)[:80]      # "haan" / "nahi" / "hmm" to "when?" means any time
            captured.append("callback_time")

        # --- apply what was captured
        if core or details:
            self._save(core, details)
            for k in captured:
                if k == "full_name":
                    self.v[k] = core["full_name"]
                elif k == "phone":
                    pass                          # confirmed after the read-back
                elif k == "consent":
                    self.v[k] = core["consent_to_contact"]
                elif k == "callback_time":
                    self.v[k] = core["preferred_callback_time"]
                elif k == "employment":
                    self.v[k] = details["employment_type"]
                elif k == "work_tenure":
                    self.v[k] = details.get("business_vintage") or details.get("time_with_current_employer")
                elif k == "existing_emi":
                    self.v[k] = details.get(k, 0)
                    if "existing_loans" in details:
                        self.v["existing_loans"] = details["existing_loans"]
                else:
                    self.v[k] = details[k]
            self._sync_reason()

        if self.asked == "loan_purpose" and ask.simple_purpose(text):       # "mujhe koi kaam hai" is the purpose, not "why did you call?"
            bank = [m for m in bank if m["id"] != "why_call"]
        if "loan_amount" in captured and not asks_something(text):          # "5 lakh tak ka loan chahiye tha" says the amount, it does not ask for one
            bank = [m for m in bank if m["id"] not in ("how_much_loan", "loan_amount_ask", "instant_loan")]
            ids = [m["id"] for m in bank]

        if "callback_time" in captured:                                  # the time has been taken: no extra "busy, call later" answer on top
            bank = [m for m in bank if m["id"] != "busy_callback"]
            if not looks_like_question(text):                            # "ek ghante baad call kar lena" is only a time, nothing else to answer
                bank = []
            ids = [m["id"] for m in bank]
        if asked in captured:                                            # the caller answered the question that was asked: only a strong, specific topic may still reply
            bank = [m for m in bank if m["score"] >= (0.75 if asked == "loan_type" and ask.loan_named(text) and asks_something(text) else 0.9)] if looks_like_question(text) or forced else []      # "main business karta hoon" is an answer, not a question
            ids = [m["id"] for m in bank]

        # --- the legacy assistant answers existing-customer / complaint / collections topics
        if any(i in LEGACY_IDS for i in ids) and not captured:
            if LEGACY_VIA_MODEL:
                return None
            m = next(m for m in bank if m["id"] in LEGACY_IDS)
            self.paused = True                                               # they are asking: no form question on top of the answer
            # nothing can be looked up here, so the application-status question gets the honest "team will confirm"; every other topic its approved answer
            reply = UNSURE if m["id"] == "status_check" else self._alt(m)
            self.cb_asked = reply.rstrip().endswith("?") and "टाइम" in reply
            return reply

        # --- everything is collected: the caller can talk about anything else
        if self.done and not captured:
            if is_ack_only(text):
                return "जी, अगर आपको कुछ और पूछना हो तो बताइए, वरना आप कॉल खत्म कर सकते हैं।"
            approved = [self._alt(m) for m in bank if m["id"] not in LEGACY_IDS][:2]
            if approved:
                return " ".join(approved)
            if offtopic_like(text) or self._off_hit or (looks_like_question(text) and not domain_like(text) and not self._unsure_ok(text)):
                return OFF_LINE
            answer = self._free(text) if (domain_like(text) or "?" in text or self._unsure_ok(text)) else None
            if answer:
                return answer
            self.unclear_after_done += 1
            return NOT_UNDERSTOOD_AGAIN[min(self.unclear_after_done, len(NOT_UNDERSTOOD_AGAIN)) - 1]

        parts = []
        if "business_city" in captured and not ack:
            ack = ask.BUSINESS_LINE.format(place=self.v["business_city"])
        if "callback_time" in captured and not ack:
            when = speak_time(self.v.get("callback_time", ""))
            if self.v.get("callback_time") == "any time":
                ack = "ठीक है जी, हमारी टीम आपको जल्दी ही कॉल करेगी।"
            elif when:
                ack = f"ठीक है जी, टीम आपको {when} कॉल करेगी।"
            else:
                ack = None
            ack = ack or "ठीक है जी, मैंने नोट कर लिया, टीम आपको उसी समय कॉल करेगी।"
        if ack:
            parts.append(ack)
        elif "full_name" in captured:
            parts.append(f"धन्यवाद {self._name()} जी।")
        elif "loan_amount" in captured:
            parts.append(f"जी, {self.v['loan_amount']} रुपये, नोट कर लिया।")
        elif captured:
            parts.append(random.choice(ACKS))
        elif asked in ("loan_type", "full_name") and re.search(r"loan|लोन|paisa|paise|rupe|udhaar|udhar", low) and not bank:
            parts.append("जी, लोन के बारे में मैं आपकी पूरी मदद करूँगी।")
            self.fails[asked] = -1                                  # not a failure: the caller just has not said which kind yet
        asked_question = False
        answered = False
        for m in bank[:2]:
            if m["id"] in LEGACY_IDS or (m["id"] in self.told and not question_here):      # repeat an answer only when the caller asks for it again
                continue
            self.told.add(m["id"])
            reply = self._alt(m)
            if self._next() is not None:
                reply = _drop_trailing_questions(reply)
            parts.append(reply)
            answered = True
            asked_question = asked_question or reply.rstrip().endswith("?")
            if m["id"] == "products_offered" and ask.asks_range(text):
                parts.append(ask.RANGE_LINE)

        if not captured and not parts:
            if is_ack_only(text):                                        # "ok", "chalo": agreement, not a failure; carry on with the same question
                self.fails[asked] = -1
                parts.append(random.choice(ACKS))
            elif not bank and (offtopic_like(text) or self._off_hit) and asked not in (None, "phone", "phone_confirm"):
                parts.append(OFF_LINE)                                   # then the form question continues
                self.fails[asked] = -1
            elif not bank and asked not in (None, "phone", "phone_confirm") and domain_like(text) and looks_like_question(text):
                answer = self._free(text)                                # a question outside the form: answer it, then continue
                if answer:
                    parts.append(answer)
                    answered = True
                    self.fails[asked] = -1
            if not parts and not bank and asked not in (None, "phone", "phone_confirm", "full_name") and ask.wants_telling(text):
                parts.append(UNSURE if domain_like(text) else ask.SAY_AGAIN_LINE)      # no approved answer: say so; nothing recognisable asked: ask again
                answered = True
                self.fails[asked] = -1

        if c.more_coming:                                               # the caller is still speaking: brief acknowledgement only
            return " ".join(parts[:1]) or random.choice(ACKS)

        if "loan_amount" in captured and (self.v.get("loan_amount") or 0) >= 1_000_000:
            self.asked = "amount_confirm"
            return f"जी, {self.v['loan_amount']} रुपये। क्या यह सही है?"
        if "phone" in captured:                                         # read the number back before trusting it
            self.asked = "phone_confirm"
            parts.append(f"आपका नंबर {self.phone_pending} है, क्या यह सही है?")
            return " ".join(parts)
        if self.asked == "phone_confirm" and self.phone_pending:
            parts.append(f"मैं दोबारा पढ़ती हूँ, आपका नंबर {self.phone_pending} है, क्या यह सही है?")
            return " ".join(parts)

        if captured == ["callback_time"] or ("consent" in captured and self.v.get("consent") == "no"):
            if self.v.get("consent") == "yes" and self.v.get("callback_time"):
                try:
                    c._run_tool("request_callback", {"note": f"{self.call.form.get('full_name', '')}: {self.call.form.get('reason', '')}; call back: {self.v['callback_time']}"})
                except Exception:
                    pass

        if self.later and "callback_time" in captured:
            c.finished = True
            return " ".join(parts)

        nxt = self._next()
        if nxt is None:
            if not self.done:
                self.done = True
                parts.append(f"ठीक है {self._name()} जी, आपकी सारी जानकारी नोट हो गई है। और कुछ पूछना हो तो पूछ लीजिए।")
            elif not parts:                                              # everything is collected and the caller said something we cannot place
                self.unclear_after_done += 1
                return NOT_UNDERSTOOD_AGAIN[min(self.unclear_after_done, len(NOT_UNDERSTOOD_AGAIN)) - 1]
            elif "callback_time" in captured:
                parts.append(ask.INVITE_LINE)                            # the time said again or changed: she still asks for other questions
            self.asked = None
            return " ".join(parts)
        if (not captured and not parts and not bank and not self.done and nxt == asked and looks_like_question(text)
                and asked not in (None, "full_name", "phone", "phone_confirm", "amount_confirm", "consent", "callback_time") and self.fails.get(asked, 0) < 1):
            self.fails[asked] = self.fails.get(asked, 0) + 1
            self.paused = True
            return ask.SAY_AGAIN_LINE
        if answered and not self.done and (question_here or looks_like_question(text) or ask.wants_telling(text)) and "phone" not in captured and "callback_time" not in captured:
            self.asked, self.paused = nxt, True                         # the customer asked: answer that, then wait. The form question comes later
            parts = [_drop_trailing_questions(p) for p in parts]
            if parts == [ask.SAY_AGAIN_LINE]:
                return ask.SAY_AGAIN_LINE
            return " ".join([p for p in parts if p] + [ask.INVITE_LINE])
        if asked_question and nxt == self.asked:
            return " ".join(parts)                                      # the approved answer already ends with a question
        self.fails[nxt] = self.fails.get(nxt, 0) + (1 if (nxt == self.asked and not captured and not answered and not parts) else 0)      # answering a question is not a failure
        if self.fails.get(nxt, 0) >= (2 if nxt in SOFT_SLOTS else 3 if nxt == "loan_type" else 6):      # the caller really cannot or will not answer this one: move on
            self.skipped.add(nxt)
            if nxt not in self.not_shared:
                self.not_shared.append(nxt)
                self._save(details={"not_shared": ", ".join(self.not_shared)})
            nxt = self._next()
            if nxt is None:
                return " ".join(parts) or random.choice(ACKS)
        self.asked = nxt
        question = self._question(nxt)
        if nxt == self.asked and not captured and not parts and self.fails.get(nxt, 0) >= 1:
            parts.append(NOT_UNDERSTOOD)
        if self.fails.get(nxt, 0) >= 2 and nxt in EXAMPLES:               # noise or a hard-to-hear answer: show what a good answer sounds like
            question += " " + EXAMPLES[nxt]
        if nxt == "consent":
            question = f"{self._name()} जी, " + question if self._name() else question
        parts.append(question)
        return " ".join(parts)

    def _question(self, slot: str) -> str:
        """The question for a slot, worded for this caller: a salary for an employee, income for a businessman, pension for a pensioner."""
        et = self.v.get("employment")
        if slot == "monthly_income":
            return random.choice(INCOME_Q.get(et, INCOME_Q["salaried"] if et is None else QUESTIONS["monthly_income"]))
        if slot == "work_tenure":
            return random.choice(TENURE_Q.get(et, TENURE_Q["salaried"]))
        return random.choice(QUESTIONS[slot])

    def _alt(self, m: dict) -> str:
        """An approved answer, or the version written for this caller's work type."""
        reply = ALT_REPLIES.get((m["id"], self.v.get("employment")), m["entry"]["reply"])
        if "{DATE}" in reply:                                            # today's date from this PC's clock, spoken in words
            import datetime
            from voice import hindi_words
            n = datetime.date.today()
            months = ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"]
            days = ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"]
            reply = reply.replace("{DATE}", f"{days[n.weekday()]}, {hindi_words(n.day)} {months[n.month - 1]} {hindi_words(n.year)}")
        return reply

    def _value_in(self, text: str, asked) -> bool:
        """True if the sentence also holds the value that was asked for."""
        if asked == "loan_amount" or asked == "monthly_income":
            return bool(parse_amount(text))
        if asked in ("existing_emi", "existing_loan_amount"):
            return bool(parse_amount(text, minimum=100))
        if asked in ("phone", "phone_confirm"):
            return len(digits_from_speech(text)) >= 4
        if asked == "work_tenure":
            return parse_duration_years(text) is not None
        if asked == "callback_time":
            return bool(speak_time(text))
        return False

    def _meant(self, text: str):
        """The reply when the customer refuses, does not know, does not want it, is busy, did not understand, or asks in their own words.
        None = an ordinary answer or question, handled as before."""
        c, asked = self.call, self.asked
        low_all = text.lower().strip()
        staying = ask.answers_running_loan(text, asked)
        if not staying and not self.done and intents.has(intents.LEAVE, low_all) and not intents.has(intents.STOP, low_all) and not intents.has(intents.NO_TALK, low_all):
            rest = re.sub(intents.LEAVE, " ", low_all)                    # what is left besides the "no loan" words
            if intents.wants_other_talk(text) or intents.has_question(rest):
                # "loan nahi chahiye, mujhe kuch aur baat karni hai" / "loan nahi chahiye, aapka office kahan hai?": the call goes on
                self._save(details={"outcome": "no loan wanted, wants to ask something else"})
                self.done, self.open_talk, self.asked = True, True, None
                if intents.has_question(rest):
                    return None                                         # what they want to know is already said: answer it
                return intents.TELL_ME_LINE
        if self.done or asked in ("amount_confirm", "phone_confirm"):
            kind = intents.read(text, None, bool(parse_amount(text)))
            if kind not in ("stop", "leave"):
                return None
        else:
            kind = intents.read(text, asked, self._value_in(text, asked))
        if staying and kind == "leave":
            return None
        if not kind:
            return None
        if kind in ("stop", "leave"):
            if self.done and kind == "leave":
                return None
            if kind == "stop":
                self._save({"consent_to_contact": "no"})
                try:
                    c._run_tool("request_callback", {"note": "DO NOT CALL: caller asked to stop calling"})
                except Exception:
                    pass
            else:
                self._save(details={"outcome": "not interested"})
            c.finished = True
            return intents.STOP_LINE if kind == "stop" else intents.NO_THANKS_LINE
        if kind == "busy" and asked in ("consent", "callback_time") and intents.has(intents.REAL_TIME, text.lower()):
            return None                                       # the time for the call back: the usual reading notes it, then asks for other questions
        if kind == "busy" and speak_time(text) and not re.search(r"\b(?:busy|vyast|meeting|driving)\b|gaadi\s+chala|\babhi\s+(?:baat|time|samay)\s+nahi", text.lower()):
            self._save({"preferred_callback_time": " ".join(text.split())[:80], "consent_to_contact": "yes"})
            self.v["callback_time"], self.v["consent"] = " ".join(text.split())[:80], "yes"
            try:
                c._run_tool("request_callback", {"note": f"{c.form.get('full_name', '')}: call back: {self.v['callback_time']}"})
            except Exception:
                pass
            self.paused = self.leaving = True
            return f"ठीक है जी, टीम आपको {speak_time(text)} कॉल करेगी। {ask.INVITE_LINE}"
        if kind == "busy":
            if intents.has(intents.REAL_TIME, text.lower()):       # "busy hoon, kal shaam ko call karna": the time is already said ("abhi" alone is not a time)
                self._save({"preferred_callback_time": " ".join(text.split())[:80], "consent_to_contact": "yes"})
                self.v["callback_time"], self.v["consent"] = " ".join(text.split())[:80], "yes"
                try:
                    c._run_tool("request_callback", {"note": f"{c.form.get('full_name', '')}: call back: {self.v['callback_time']}"})
                except Exception:
                    pass
                self.later, c.finished = True, True
                when = speak_time(text)
                return f"ठीक है जी, टीम आपको {when} कॉल करेगी।" if when else "ठीक है जी, मैंने नोट कर लिया, टीम आपको उसी समय कॉल करेगी।"
            self.later, self.asked = True, "callback_time"
            self._save({"consent_to_contact": "yes"})              # they ask to be called later
            self.v["consent"] = "yes"
            return intents.BUSY_LINE
        if kind == "any_time":
            when = " ".join(text.split())[:80]
            self._save({"preferred_callback_time": when, "consent_to_contact": "yes"})
            self.v["callback_time"], self.v["consent"] = when, "yes"
            return self._carry_on("ठीक है जी, हमारी टीम आपको जल्दी ही कॉल करेगी।")
        if asked not in QUESTIONS and asked != "work_tenure":      # (its wording depends on the kind of work)
            return None
        if kind == "unsure":
            question = self._question(asked)
            return " ".join([intents.AGAIN_LINE, question] + ([EXAMPLES[asked]] if asked in EXAMPLES else []))
        if kind == "why":
            return intents.WHY_LINE + " " + self._question(asked)
        if kind == "need_money":
            return intents.HELP_LINE + " " + self._question(asked)
        if kind == "home":
            self._save(details={"employment_type": "not-earning"})
            self.v["employment"] = "not-earning"
            return self._carry_on(intents.SKIP_LINE)
        # refuse, dont_know, any_loan, max_amount, varies: leave this one out, note it for the team, and go on
        self.skipped.add(asked)
        self.not_shared.append(asked)
        note = {"not_shared": ", ".join(self.not_shared)}
        if asked == "loan_purpose":
            note["loan_purpose"] = "not shared"
        self._save(details=note)
        return self._carry_on(intents.AMOUNT_LINE if kind == "max_amount" else intents.SKIP_LINE)

    def _carry_on(self, first: str) -> str:
        """`first`, then the next question (or the closing line when nothing is left to ask)."""
        if self.later and "callback_time" in self.v:
            self.call.finished = True
            return first
        nxt = self._next()
        if nxt is None:
            self.done, self.asked = True, None
            return f"{first} ठीक है {self._name()} जी, आपकी सारी जानकारी नोट हो गई है। और कुछ पूछना हो तो पूछ लीजिए।"
        self.asked = nxt
        question = self._question(nxt)
        if nxt == "consent" and self._name():
            question = f"{self._name()} जी, " + question
        return f"{first} {question}"

    def _next(self):
        if self.asked == "existing_loan_amount" and self.v.get("existing_loans") == "yes" and ("existing_loan_amount" in self.v or "existing_loan_amount" in self.skipped) \
                and "existing_emi" not in self.v and "existing_emi" not in self.skipped:
            return "existing_emi"                                  # about the same loan: its EMI straight after its amount
        for s in SLOTS:
            if s == "callback_time" and self.v.get("consent") != "yes":
                continue
            if s in self.v or s in self.skipped:
                continue
            if s in ("existing_emi", "existing_loan_amount") and self.v.get("existing_loans") != "yes":
                continue
            if s == "work_tenure" and self.v.get("employment") not in ("salaried", "self-employed"):
                continue
            if s == "phone" and self.call.form.get("phone") and "phone" in self.call.confirmed:
                continue
            if s == "monthly_income" and self.v.get("employment") is None and False:
                continue
            return s
        return None

    @staticmethod
    def _guard_ok(answer: str, question: str, knowledge: str) -> bool:
        """Runtime check of an AI-written answer before it is spoken: no invented numbers, no promises, no list formatting."""
        if re.search(r"(^|\s)\d+[.)]\s", answer):                              # "1. ..." lists read badly on a phone
            return False
        if re.search(r"गारंटी|पक्का मंज़ूर|पक्का मंजूर|अप्रूव हो जाएगा|मंज़ूर हो जाएगा|मंजूर हो जाएगा|ज़रूर पास", answer):
            return False
        for w in re.findall(r"[ऀ-ॿ]+", answer):                              # an amount or percentage said in words is invented unless the caller said it
            if w in ("लाख", "हज़ार", "हजार", "करोड़", "करोड", "प्रतिशत", "परसेंट") and w not in question:
                return False
        allowed = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", knowledge + " " + question)}
        for n in re.findall(r"\d[\d,]*", answer):
            if n.replace(",", "").rstrip(".") not in allowed:
                return False                                                      # a number that is in neither the approved facts nor the caller's own words
        return True

    def _unsure_ok(self, text: str) -> bool:
        """True when a question sounds like finance even without a keyword (then the honest 'team will confirm' answer is better than the off-topic line)."""
        return bool(re.search(r"\b(paisa|paise|rupay|rupaye|byaaj|bank|loan|lon|emi|kist|account|khata|fund|money|tax|insurance|scheme|rate|charge|fees?"
                              r"|kisht|kishta|installments?|jama|bharna|bharni|baaki|bakaya|due|balance|penalty|panalty|top\s?-?up|tenure|badh\w*|ghat\w*|wheeler|gaadi|gadi|car|bike|tractor|truck"
                              r"|plot|zameen|makaan|dukaan|cibil|score|payment|approval|approve|disburs\w*|documents?|processing|foreclos\w*|closure|noc|sood|byaj|karza?|udhaar)\b", text.lower()))

    def _free(self, text: str):
        """_free_raw, plus a local note of every question she could not answer, for the team to review (calls/unanswered.jsonl; nothing leaves this PC)."""
        out = self._free_raw(text)
        if out == UNSURE:
            try:
                import json
                import os
                import time

                folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "calls")
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, "unanswered.jsonl"), "a", encoding="utf-8") as f:
                    f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "question": text, "caller_type": self.v.get("employment"), "loan_type": self.v.get("loan_type")}, ensure_ascii=False) + chr(10))
            except OSError:
                pass
        return out

    def _free_raw(self, text: str):
        """A short grounded answer for anything the flow has no answer for (company, loan details, CIBIL, small talk). None on any problem."""
        import os as _os2

        if _os2.environ.get("FREE_LLM", "0") != "1":                       # default: only approved answers, otherwise the honest "not sure"
            return UNSURE
        try:
            import brain

            form = self.call.form
            facts = {k: v for k, v in form.items() if k in ("full_name", "category", "reason")}
            facts.update({k: v for k, v in (form.get("details") or {}).items() if not str(k).startswith(("crm_", "identity"))})
            known = ", ".join(f"{k}: {v}" for k, v in facts.items() if v)
            system = FREE_RULES + brain.KNOWLEDGE + "\n" + COMPANY_INFO + "\n" + GENERAL_FINANCE + "\nकॉल में अब तक कॉलर ने बताया: " + (known or "कुछ नहीं") + "।"
            msgs = [{"role": "system", "content": system}]
            for m in self.call.history[1:][-8:]:
                if m.get("role") in ("user", "assistant") and isinstance(m.get("content"), str) and m["content"] and not m.get("tool_calls"):
                    msgs.append({"role": m["role"], "content": m["content"]})
            strong = [m for m in replybank.match(text) if m["score"] >= 0.75]
            guide = replybank.hint(text) if strong else ""
            msgs.append({"role": "user", "content": text + ("\n" + guide if guide else "")})
            r = brain._llm.chat.completions.create(model=brain.LLM_MODEL, messages=msgs, max_tokens=90, temperature=0.3, timeout=9)
            out = voice.sanitize_reply((r.choices[0].message.content or "").strip())
            if r.choices[0].finish_reason == "length":
                done_sentences = [x for x in voice.split_sentences(out) if x.rstrip()[-1:] in "।.?!"]
                out = " ".join(done_sentences)
            english = not re.search(r"[ऀ-ॿ]", text) and not re.search(r"\b(hai|hoon|hu|kya|kaise|mujhe|mera|aap|nahi|haan|batao)\b", text.lower())
            if not out or (not english and not re.search(r"[ऀ-ॿ]", out)):
                return UNSURE
            if not self._guard_ok(out, text, brain.KNOWLEDGE + COMPANY_INFO + GENERAL_FINANCE):
                print("   [flow] free answer blocked by the guard:", out[:80], flush=True)
                return UNSURE
            for latin, deva in (("EMI", "ईएमआई"), ("CIBIL", "सिबिल"), ("KYC", "केवाईसी"), ("OTP", "ओटीपी"), ("PAN", "पैन"), ("NBFC", "एनबीएफसी"), ("AI", "एआई")):
                out = out.replace(latin, deva)
            return " ".join(voice.split_sentences(out)[:2])
        except Exception as e:
            print(f"   [flow] free answer failed: {type(e).__name__}: {e}", flush=True)
            return UNSURE

    def _llm_name(self, text: str):
        """A name said in Devanagari must be written in English letters for the form."""
        try:
            import json

            import brain

            r = brain._llm.chat.completions.create(model=brain.LLM_MODEL, response_format={"type": "json_object"}, max_tokens=60, temperature=0,
                                                   messages=[{"role": "user", "content": 'The caller said (Hindi): "%s". Reply ONLY JSON {"name": "<their name written in English letters, or empty>"}.' % text}])
            name = json.loads(r.choices[0].message.content).get("name", "")
            return name.title() if re.fullmatch(r"[A-Za-z .]{2,40}", name or "") else None
        except Exception:
            return None


if __name__ == "__main__":      # typed test: python flow.py   (uses the real Call, needs LLM env only for non-flow turns)
    import sys

    import brain

    sys.stdout.reconfigure(encoding="utf-8")
    call = brain.Call("enquiry", on_form=lambda v, ch, f, k: print("   [form]", v))
    call.start_with("नमस्ते, मैं रिया हूँ। कृपया अपना पूरा नाम बताइए।")
    while True:
        print("Ria:", call.reply(input("You: ")))
