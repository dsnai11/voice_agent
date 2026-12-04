"""Ria notes things in the background but does not SAY that she is noting them (owner's request, 2026-12-04: hearing "noted" puts customers off).

Applied to what is spoken and shown, in one place; the reply rules and the saved details are unchanged. An honest answer to "is this call recorded or
saved?" is left as it is.
"""
import re

KEEP = ("जानकारी नोट और सेव की जाती है", "जाणकारी नोट अर सेव", "માહિતી નોંધવામાં અને સાચવવામાં", "conversation are noted and saved")                       # the privacy answer: a customer who asks is told the truth

_HINDI = [
    # Marwari / Rajasthani (before the Hindi rules, which would cut its sentences wrongly)
    (r"(?:म्हैं )?(?:आपरो )?कॉलबैक नोट कर लूं हूं, कुणसे टाइम पर करवाऊं\?", "आपनै कुणसे टाइम पर कॉल करां?"),
    (r"कांई म्हैं आपरी डिटेल नोट करने टीम सूं कॉल करवा देवूं\?", "कांई म्हैं टीम सूं कॉल करवा देवूं?"),
    (r"(?:कांई )?(?:म्हैं )?कॉलबैक नोट कर लूं\?", "कांई म्हे आपनै कॉल करां?"),
    (r",\s*म्हैं (?:कॉलबैक |आपरी रिक्वेस्ट )?नोट कर लूं हूं।", "।"),
    (r"आपरी सगळी जाणकारी नोट हो गई है, अर ", ""),
    (r"(?:,\s*)?आपरी सगळी जाणकारी नोट हो गई है।", "।"),
    (r"आपरी जाणकारी नोट हो गई है अर ", ""),
    (r"आपरी डिटेल नोट करने टीम", "टीम"),
    (r"आपरी बात म्हैं नोट कर लूं हूं, ", ""),
    (r"आपरी शिकायत म्हैं अबार नोट कर लूं हूं।", "आपरी शिकायत म्हैं टीम तांई पुगाऊंली।"),
    (r"म्हैं आपरी बात अर डिटेल्स नोट कर लूं हूं अर ", ""),
    (r"म्हैं आपरी डिटेल(?:्स)? नोट कर लूं हूं ताकि ", ""),
    (r"हटावण सारू नोट कर लूं हूं।", "हटावण सारू टीम नै कै देवूंली।"),
    (r"म्हैं (?:आपरी रिक्वेस्ट |आपरी डिटेल(?:्स)? |ओ नंबर )?नोट कर लूं हूं।\s*", ""),
    (r"म्हैं इणनै अबार नोट कर री हूं अर ", "म्हैं "),
    (r"म्हैं ओ नोट कर लियो है अर ", "म्हैं "),
    (r"(?:अबै )?म्हैं नोट कर लियो(?: है)? कै\s+", ""),
    (r"आप जो बतायो वो नोट है।", "आप जो बतायो वो म्हारै कनै है।"),
    (r"पैली सूं नोट है।", "ही चुण्योड़ो है।"),
    (r"ओ ई नंबर नोट है।", "ओ ई नंबर है।"),
    (r"(आपरो (?:नाम|नंबर) .+?) नोट है।", r"\1 है।"),
    (r"लोन री पूछताछ नोट करणो", "लोन री पूछताछ करणो"),
    (r"बेसिक जाणकारी नोट करूं हूं।", "बेसिक जाणकारी पूछूं हूं।"),
    (r"जाणकारी अठै नोट करूंली।", "जाणकारी अठै लेवूंली।"),
    # asking for a callback time
    (r"(?:मैं )?(?:आपका )?कॉलबैक नोट कर लेती हूँ, किस टाइम पर (?:कॉल )?करवाऊँ\?", "आपको किस टाइम पर कॉल करवाऊँ?"),
    (r"क्या (?:मैं )?कॉलबैक नोट कर लूँ\?", "क्या हम आपको कॉल करें?"),
    # "..., I will note it." at the end of a sentence (before anything else, so no comma is left hanging)
    (r",\s*मैं (?:आपकी रिक्वेस्ट |इसे |कॉलबैक )?नोट कर लेती हूँ।", "।"),
    # details / complaint / do-not-call
    (r"मैं आपकी डिटेल(?:्स)? नोट कर लेती हूँ ताकि टीम आपको सबसे ठीक ऑफ़र बता सके।", "टीम आपको सबसे ठीक ऑफ़र बताएगी।"),
    (r"मैं आपकी डिटेल(?:्स)? नोट कर लेती हूँ।\s*", ""),
    (r"क्या मैं आपकी डिटेल नोट करके टीम से कॉल करवा दूँ\?", "क्या मैं टीम से कॉल करवा दूँ?"),
    (r"आपकी डिटेल नोट करके टीम", "टीम"),
    (r"मैं सिर्फ़ बेसिक जानकारी नोट करती हूँ।", "मैं सिर्फ़ बेसिक जानकारी पूछती हूँ।"),
    (r"आपकी सारी जानकारी नोट हो गई है, और ", ""),
    (r"हटवाने के लिए नोट कर लेती हूँ।", "हटवाने के लिए टीम को बता दूँगी।"),
    (r"आपकी शिकायत मैं अभी नोट कर लेती हूँ।", "आपकी शिकायत मैं टीम तक पहुँचाऊँगी।"),
    # things read back
    (r"आपका नंबर नोट कर लिया है।", "आपका नंबर मिल गया।"),
    (r"(सिबिल स्कोर \S+) नोट कर लिया है।", r"\1 है।"),
    (r"(आपका (?:नाम|नंबर) .+?) नोट है।", r"\1 है।"),
    (r"यही नंबर नोट है।", "यही नंबर है।"),
    (r"रुपये ही नोट है।", "रुपये ही है।"),
    (r"(बताया था), वो नोट है।", r"\1।"),
    (r"जो आपने बताया वो नोट है।", "जो आपने बताया, वो मेरे पास है।"),
    (r"पहले से नोट है।", "ही चुना हुआ है।"),
    (r"लोन की पूछताछ नोट करना", "लोन की पूछताछ करना"),
    # "your details are noted"
    (r"जितनी जानकारी मिली है वो मैंने नोट कर ली है।", "धन्यवाद।"),
    (r"आपकी (?:सारी )?(?:जानकारी|जाणकारी) नोट हो (?:गई|गी) है\s*(?:और|अर)\s+", ""),
    (r"(?:,\s*)?आपकी (?:सारी )?जानकारी नोट हो गई है।", "।"),
    # "I note your complaint / request / words"
    (r"आपकी बात मैं नोट कर लेती हूँ,\s*", ""),
    (r"मैं (?:आपकी )?(?:बात और डिटेल्स|रिक्वेस्ट|बात) नोट कर लेती हूँ (?:और|,)\s*", ""),
    (r"मैं (?:आपकी रिक्वेस्ट|आपकी बात|इसे|इस नंबर को) नोट कर लेती हूँ,\s*", ""),
    (r"(?:मैं )?(?:आपकी रिक्वेस्ट|आपकी बात|इस नंबर को|इसे) नोट कर लेती हूँ।\s*", ""),
    (r"मैं नोट कर लेती हूँ।\s*", ""),
    (r",\s*मैं नोट कर लेती हूँ।", "।"),
    (r"मैं इसे अभी नोट कर रही हूँ और ", "मैं "),
    (r"आपकी रिक्वेस्ट नोट करके ", ""),
    (r"मैंने आपकी (?:बात|परेशानी|बताई हुई तारीख़) नोट कर (?:ली|लिया) है[।,]\s*", ""),
    (r"मैंने ये नोट कर लिया है और ", "मैं "),
    # "I have noted that ..."
    (r"(?:माफ़ कीजिए, )?(?:अब )?मैंने नोट कर लिया(?: है)? कि\s+", ""),
    (r"मैंने नोट कर लिया(?: है)?,\s*", ""),
    (r",?\s*मैंने नोट कर लिया(?: है)?।", "।"),
    # "..., noted."
    (r",\s*नोट कर (?:लिया|लिए|ली|लियो)(?: है)?।", "।"),
    (r"\s+नोट कर (?:लिया|लिए|ली|लियो)(?: है)?।", "।"),
    (r",?\s*नोट कर (?:लिया|लिए|ली|लियो)(?: है)?,\s*", ", "),
]
_OTHER = [
    # Gujarati ("registered" words such as નોંધાયેલી એનબીએફસી are left alone)
    (r"હું (?:તમારું )?કૉલબૅક નોંધી લઉં છું, કયા સમયે કરાવું\?", "તમને કયા સમયે કૉલ કરાવું?"),
    (r"શું (?:હું )?કૉલબૅક નોંધી લઉં\?", "શું અમે તમને કૉલ કરીએ?"),
    (r",\s*હું (?:કૉલબૅક |તમારી રિક્વેસ્ટ )?નોંધી લઉં છું\.", "."),
    (r"શું હું તમારી વિગતો નોંધીને ", "શું હું "),
    (r"તમારી વિગતો નોંધીને ", ""),
    (r"તમારી (?:બધી )?માહિતી નોંધાઈ ગઈ છે,? અને ", ""),
    (r"(?:,\s*)?તમારી બધી માહિતી નોંધાઈ ગઈ છે\.", "."),
    (r"તમારી વાત હું નોંધી લઉં છું, ", ""),
    (r"તમારી ફરિયાદ હું અત્યારે નોંધી લઉં છું\.", "તમારી ફરિયાદ હું ટીમ સુધી પહોંચાડીશ."),
    (r"હું તમારી વાત અને વિગતો નોંધી લઉં છું અને ", ""),
    (r"હું તમારી વિગતો નોંધી લઉં છું જેથી ", ""),
    (r"કઢાવવા માટે નોંધી લઉં છું\.", "કઢાવવા માટે ટીમને કહીશ."),
    (r"હું (?:તમારી રિક્વેસ્ટ |તમારી વિગતો |આ નંબર )?નોંધી લઉં છું\.\s*", ""),
    (r"હું આને અત્યારે નોંધી રહી છું અને ", "હું "),
    (r"મેં આ નોંધી લીધું છે અને ", ""),
    (r"મેં નોંધ્યું કે ", ""),
    (r"તમે જે કહ્યું તે નોંધાયેલું છે\.", "તમે જે કહ્યું તે મારી પાસે છે."),
    (r"પહેલેથી નોંધેલી છે\.", "જ પસંદ કરેલી છે."),
    (r"આ જ નંબર નોંધાયેલો છે\.", "આ જ નંબર છે."),
    (r"(તમારું (?:નામ|નંબર) .+?) નોંધાયેલું છે\.", r"\1 છે."),
    (r"(સિબિલ સ્કોર \S+) નોંધી લીધો છે\.", r"\1 છે."),
    (r"નંબર નોંધી લીધો છે\.", "નંબર મળી ગયો છે."),
    (r"લોનની પૂછપરછ નોંધવાનું", "લોનની પૂછપરછ લેવાનું"),
    (r"બેઝિક માહિતી નોંધું છું\.", "બેઝિક માહિતી પૂછું છું."),
    (r"માહિતી અહીં નોંધીશ\.", "માહિતી અહીં લઈશ."),
    # English: the whole phrases, most specific first
    (r"Shall I note a callback\?|shall I note a callback\?", "shall we call you?"),
    (r"I will note a callback, at what time should I arrange it\?", "At what time should we call you?"),
    (r", and I will note a callback\.", ", and we will call you."),
    (r"Shall I note your details and have our team call you\?", "Shall I have our team call you?"),
    (r"Our team will note your details and ", "Our team will "),
    (r"I will note your details so that our team can give you the best offer\.", "Our team will give you the best offer."),
    (r"I will note what you said, and the team", "The team"),
    (r"I will note down what you said and your details, and a colleague", "A colleague"),
    (r"please tell me and I will note your number to be removed from the call list\.", "please tell me and I will ask the team to remove your number from the call list."),
    (r"(Please [^.?!]*?(?:loan number|payment date|by that day)[^.?!]*?), I will note (?:it|them|your request)\.", r"\1."),
    (r"My work is to note down loan enquiries and", "My work is to take loan enquiries and"),
    (r"and I only note basic information\.", "and I only ask for basic information."),
    (r"I am noting this right now and I will", "I will"),
    (r"I am noting your complaint right now\.", "I will take your complaint to the team."),
    (r"(?:All your|all your) details are noted, and our team", "Our team"),
    (r"(?:Your|your) details are noted and our team", "our team"),
    (r", all your details are noted\.", "."),
    (r"I have noted whatever information I received\.", "Thank you."),
    (r"I have noted your number\.", "I have your number."),
    (r"I have noted (\d+) loans, (\d+) rupees in total\.", r"\1 loans, \2 rupees in total."),
    (r"I have noted your CIBIL score of (\d+)\.", r"Your CIBIL score is \1."),
    (r"I have noted the ([a-z ]+?(?:loan|property))\.", r"The \1."),
    (r"(?:Yes, )?the ([a-z ]+?(?:loan|property)) is already noted\.", r"Yes, the \1."),
    (r"Sorry, I have now noted that you run your own business\.", "Sorry, so you run your own business."),
    (r"Sorry, what you told me is noted\.", "Sorry, I have what you told me."),
    (r"Yes, this is the number I have noted\.", "Yes, this is your number."),
    (r"Your name is noted as ", "Your name is "),
    (r"I will note (?:it|this number|your request|your details)\.\s*", ""),
    # English
    (r"\bNoted,\s+(?=\S)", ""),
    (r",\s*noted\.", "."),
    (r"\bI have noted (?:down )?that\s+", ""),
    (r"\bI(?: have|'ve) noted (?:it|this|that|your request|your details|your complaint)(?: down)?(?:\s+and|,)\s+", ""),
    (r"\bI(?: have|'ve) noted (?:it|this|that)(?: down)?\.\s*", ""),
    (r"\bI will note (?:it|this|your request|your complaint)(?: down)?(?:\s+and|,)\s+", ""),
    (r"\bYour details (?:have been|are) noted(?: down)?(?:,)? and\s+", ""),
    # Gujarati
    (r",\s*નોંધી (?:લીધા|લીધું|લીધી)(?: છે)?\.", "."),
    (r"\s+નોંધી (?:લીધા|લીધું|લીધી)(?: છે)?\.", "."),
    (r"મેં નોંધી લીધું(?: છે)?(?: કે|,)\s*", ""),
]


def clean(text: str) -> str:
    """The reply as it is to be said."""
    if not text or any(k in text for k in KEEP):
        return text
    out = text
    for pattern, with_ in _HINDI + _OTHER:
        out = re.sub(pattern, with_, out)
    out = re.sub(r"\s+([।.?,])", r"\1", out)
    out = re.sub(r"([।.?])\s*[।.]+", r"\1", out)
    out = re.sub(r"^\s*[।.,]\s*", "", re.sub(r"\s{2,}", " ", out)).strip()
    if out and out[0].islower():
        out = out[0].upper() + out[1:]
    return out or "ठीक है जी।"
