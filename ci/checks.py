"""Checks that GitHub runs on every push. They use only files in this repository and made-up callers:
no recordings, no saved calls, no AI model, no voice, no passwords or keys.

Run from the repository folder:   python ci/checks.py

When a fault in Ria's replies is fixed, add a made-up example of it here in the same push.
"""
import contextlib, io, json, os, subprocess, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
sys.path.insert(0, ROOT)
sys.stdout.reconfigure(encoding="utf-8")
os.environ["CLASSIFIER"] = "0"
os.environ["FREE_LLM"] = "0"                                          # only approved answers
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:9/v1"                  # nothing listens here: the reply rules must work without a model
os.environ["LLM_MODEL"] = "none"
os.environ["COMPANY_XLSX"] = os.path.join(tempfile.mkdtemp(), "company_data.xlsx")      # never write next to the code

results = []


def check(label, ok, extra=""):
    results.append(bool(ok))
    if not ok:
        print("FAILED:", label, "|", str(extra)[:300])


tracked = subprocess.run(["git", "ls-files", "-z"], capture_output=True, check=True).stdout.decode("utf-8").split("\0")
tracked = [f for f in tracked if f]

# 1. private files must never be in the repository
for f in tracked:
    low = f.lower()
    private = (low.endswith((".wav", ".mp3", ".m4a", ".ogg", ".key", ".crt", ".pem", ".db")) or low == ".env"
               or low.startswith(("calls/", "certs/", "voice_ref/", "approved/", "voice_recordings", "testdata/", "logs/"))
               or low in ("knowledge/branches.json", "knowledge/heard_places.json", "knowledge/local_facts.json", "company_data.xlsx"))
    check(f"private file is not in the repository: {f}", not private)

# 2. every Python file has valid syntax, every data file is readable
for f in tracked:
    if f.endswith(".py"):
        try:
            compile(open(f, encoding="utf-8-sig").read(), f, "exec")
            check(f, True)
        except SyntaxError as e:
            check(f"syntax: {f}", False, e)
    elif f.endswith(".json"):
        try:
            json.load(open(f, encoding="utf-8-sig"))
            check(f, True)
        except ValueError as e:
            check(f"data file: {f}", False, e)

# 3. a few made-up conversations through Ria's reply rules
import ask, brain, flow  # noqa: E402


def talk(*lines):
    call = brain.Call("enquiry", on_form=lambda *a: None)
    call.start_with("नमस्ते")
    reply = ""
    with contextlib.redirect_stdout(io.StringIO()):
        for line in lines:
            reply = call.reply(line) or ""
    return call, reply


NAME = "Mera naam Asha Kumar hai"
call, r = talk(NAME)
check("name taken, loan type asked", call.flow.v.get("full_name") and call.flow.asked == "loan_type", (call.flow.v, r))
call, r = talk(NAME, "Mujhe vehicle loan chahiye")
check("vehicle loan understood", call.flow.v.get("loan_type") == "vehicle" and call.flow.asked == "loan_amount", (call.flow.v, r))
call, r = talk(NAME, "Mujhe loan nahi chahiye, mujhe kuch aur baat karni hai.", "Mujhe loan ke baare mein discussion karna hai.")
check("wants to discuss a loan after saying no", call.flow.asked == "loan_type" and flow.UNSURE not in r and not call.finished, r)
call, r = talk(NAME, "Vehicle loan", "Mujhe loan ke baare mein discussion karna hai.")
check("loan talk in the middle of the form", call.flow.asked == "loan_amount" and flow.UNSURE not in r, r)
call, r = talk(NAME, "Vehicle loan", "Kya aapki company mein bhains par loan milta hai?")
check("nothing approved: no company introduction instead", flow.UNSURE in r, r)
call, r = talk(NAME, "Vehicle loan", "Aap call kaat do")
check("the call ends when asked", call.finished, r)
call, r = talk(NAME, "Business ke liye chahiye")
check("'business ke liye' chooses the business loan", call.flow.v.get("loan_type") == "business", (call.flow.v, r))
call, r = talk(NAME, "Vehicle loan", "Aapki company ka share price kya hai?")
check("share price: nothing approved", flow.UNSURE in r, r)
call, r = talk(NAME, "Aapki company ke baare mein batao")
check("company introduction still given", "जयपुर" in r, r)
FORM = (NAME, "Personal loan", "paanch lakh", "shaadi ke liye", "job karta hoon", "tees hazaar")
call, r = talk(*FORM)
asked_next = call.flow.asked
check("salary noted and the form moves on", call.flow.v.get("monthly_income") and asked_next != "monthly_income", (call.flow.v, asked_next, r))
call, r = talk(*FORM, "Mujhe vehicle loan ke baare mein bhi batao")
asks_salary = any(q in r for qs in flow.INCOME_Q.values() for q in qs) or any(q in r for q in flow.QUESTIONS["monthly_income"])
check("another loan asked about: salary is not asked again", not asks_salary and call.flow.v.get("monthly_income"), (call.flow.v, r))
call, r = talk(NAME, "Personal loan", "Mera CIBIL score paanch sau hai")
check("a low CIBIL score never ends the call", not call.finished, r)
call, r = talk(NAME, "Personal loan", "paanch lakh", "Theek hai, bye, phone rakhta hoon")
check("goodbye in the middle of the form ends the call", call.finished, r)
for line in ("Meri EMI ke baare mein baat karni hai.", "Loan ke baare mein interest rate kitna hai poochna hai."):
    check(f"not plain loan talk: {line}", not ask.wants_loan_talk(line))

OPEN = [NAME, "Mujhe loan nahi chahiye, mujhe kuch aur baat karni hai."]
for line in ("Kitna badh sakta hai, badhaana chahe to?", "Penalty kitni lagegi?", "Do wheeler par milega kya?"):
    call, r = talk(*OPEN, line)
    check(f"loan question is not called 'outside my work': {line}", "सिर्फ़ लक्ष्मी इंडिया फाइनेंस" not in r, r)
for line in ("Aaj mausam kaisa hai?", "Cricket match kaun jeeta?"):
    call, r = talk(*OPEN, line)
    check(f"real off-topic is still declined: {line}", "सिर्फ़ लक्ष्मी इंडिया फाइनेंस" in r, r)

for line, want in (("Complaint kahan karun?", "शिकायत"), ("EMI ka payment kahan karun", "यूपीआई"), ("Late charge laga diya", "कलेक्शंस"), ("Loan band karna hai kitna dena hoga", "कॉलबैक")):
    t0 = __import__("time").time()
    call, r = talk(NAME, "Personal loan", line)
    check(f"answered at once from the approved bank, not by waiting for a model: {line}", want in r and __import__("time").time() - t0 < 5, r)
call, r = talk(NAME, "Personal loan", "Personal loan kitne mahine ka hota hai?")
check("loan tenure is answered", "बारह से छत्तीस" in r, r)
call, r = talk(NAME, "Personal loan", "Abhi paise nahi hain", "Parson shaam ko")
check("a bare time after 'what time should I call' is taken", call.flow.v.get("callback_time") and "समझ नहीं" not in r, (call.flow.v, r))

# 4. the hard-clip list: only plain clip numbers can be asked for, and saving needs a real clip
import hardclips  # noqa: E402

for bad in ("../x", "..%2F..%2Fserver.py", "", "abc", "1796000000000.wav"):
    check(f"strange clip name refused: {bad!r}", hardclips.audio_path(bad) is None and not hardclips.save(bad, "noise"))
check("loud sound with no words is listed", hardclips.signs_for("", 2.0, 0.2, 0.001) == ["sound with no words heard"])
check("faint sound with no words is not listed", hardclips.signs_for("", 2.0, 0.005, 0.001) == [])
server = open("server.py", encoding="utf-8").read()
for route in ("def clips_page", "def api_clips", "def api_clip_audio", "def api_clip_save"):
    check(f"{route} is limited to this computer", "_this_pc_only(request)" in server.split(route, 1)[-1][:400])

# 5. replaying saved calls to prepare the voice: made-up calls, a throwaway data file, the real one never touched
import openpyxl, tempfile  # noqa: E402
tmp = tempfile.mkdtemp()
book = openpyxl.Workbook()
sheet = book.active
sheet.title = "enquiries"
sheet.append(["started_at", "duration_s", "transcript"])
sheet.append(["2026-01-01 10:00:00", 60, "\n".join(["Agent: कौन सा लोन चाहिए?", "Caller: Mera naam Asha Kumar hai.", "Agent: धन्यवाद।", "Caller: Personal loan chahiye.",
                                                  "Caller: Paanch lakh.", "Caller: Complaint kahan karun?"])])
sheet.append(["2026-01-01 11:00:00", 60, "\n".join(["Caller: Mera naam Ravi Verma hai.", "Caller: Business loan.", "Caller: Kal subah call kar lena"])])
source = os.path.join(tmp, "calls.xlsx")
book.save(source)
before = open(source, "rb").read()
result = subprocess.run([sys.executable, "replay_pieces.py", source, os.path.join(tmp, "pieces.json")], capture_output=True, timeout=300)
check("replay of made-up calls ran", result.returncode == 0, result.stderr[-300:])
found = json.load(open(os.path.join(tmp, "pieces.json"), encoding="utf-8")) if result.returncode == 0 else {"calls": 0, "pieces": []}
check("both made-up calls replayed and spoken pieces found", found["calls"] == 2 and len(found["pieces"]) >= 4, found["calls"])
check("the saved calls file is untouched", open(source, "rb").read() == before)

# 6. the Excel export of customer details: made-up calls only
import io as _io, export_excel  # noqa: E402
book = openpyxl.Workbook()
sheet = book.active
sheet.title = "enquiries"
sheet.append(["call_id", "status", "started_at", "duration_s", "full_name", "phone", "details_json", "transcript"])
sheet.append(["c1", "submitted", "2026-01-02 10:00:00", 60, "Asha Kumar", "5551234", json.dumps({"loan_type": "personal", "loan_amount": 500000}), "Caller: PRIVATE WORDS"])
sheet.append(["c2", "partial", "2026-01-03 10:00:00", 30, "x", "", "{}", "Caller: MORE PRIVATE WORDS"])
sheet.cell(row=3, column=5).data_type = "s"
sheet.cell(row=3, column=5).value = "=1+1"
sheet.cell(row=3, column=5).data_type = "s"
path = os.path.join(tmp, "export_source.xlsx")
book.save(path)
data, count = export_excel.build(path)
sheet_out = openpyxl.load_workbook(_io.BytesIO(data))
cells = [c.value for w in sheet_out for row in w.iter_rows() for c in row]
check("export has both made-up customers", count == 2, count)
check("export never carries the call text", not any("PRIVATE" in str(v) for v in cells))
check("export never contains a formula", not any(c.data_type == "f" for w in sheet_out for row in w.iter_rows() for c in row))
check("export can be limited to customers with a mobile number", export_excel.build(path, with_phone=True)[1] == 1)
server_text = open("server.py", encoding="utf-8").read()
check("export: latest call only when asked", export_excel.build(path, latest=True)[1] == 1)
check("export: route sends the latest call when no dates are chosen", "latest=not (start or end)" in server_text)
check("export route is limited to this computer", "_this_pc_only(request)" in server_text.split("def api_export_customers", 1)[-1][:500])

# 7. who may open the customer-data pages: this computer only (by localhost or by its own network address), never another computer
import localonly  # noqa: E402

OWN = {"192.0.2.10"}                                   # a made-up address for "this computer"
for label, args, want in (("localhost", ("127.0.0.1", "localhost", None), True), ("own network address", ("192.0.2.10", "192.0.2.10", None), True),
                          ("another computer", ("192.0.2.77", "192.0.2.10", None), False), ("another computer saying localhost", ("192.0.2.77", "localhost", None), False),
                          ("unknown host name", ("127.0.0.1", "evil.example", None), False), ("page from another website", ("127.0.0.1", "localhost", "evil.example"), False)):
    check(f"customer-data pages, {label}: {'allowed' if want else 'refused'}", localonly.is_this_pc(*args, own=OWN) == want)

# 8. collection calls: the owner-approved answers and whole calls (made-up customer from demo_crm)
import collection  # noqa: E402


def ria_call(*lines):
    c = collection.CollectionCall(collection.customer("ram"))
    out = ""
    for x in lines:
        if c.finished:
            break
        out = c.reply(x)
    return c, out


for text, key, ends in (("Raat ko call mat karna", "call_hours", False), ("Dhamki mat do", "harassment", True), ("Main RBI mein complaint karunga", "complaint_escalation", True),
                        ("EMI ki date kya hai har mahine?", "emi_due", False), ("Meri CIBIL kharab ho jayegi kya?", "credit_impact", False), ("Legal notice bhejoge kya?", "legal_unsure", False),
                        ("Kuch din ka time mil sakta hai?", "extension", False), ("Foreclosure charge lagega kya?", "foreclosure", False), ("Ye charge kis liye laga hai?", "penalty", False)):
    c, out = ria_call("Haan", text)
    check(f"collection answer: {text}", out == c.say[key] and c.finished == ends, out[:50])
c, out = ria_call("Haan", "Raat ko call mat karna", "Subah das baje")
check("a calling-time request is a callback, not 'never call'", c.outcome == "callback", c.outcome)
c, out = ria_call("Haan", "Mujhe call mat karo")
check("a real 'do not call' still stops", c.outcome == "stop_calling", c.outcome)
for turns, want in ((["Haan", "Nahi", "Kal tak kar dunga"], "promise_to_pay"), (["Haan", "Pehle hi de chuka hoon", "Kal PhonePe se"], "paid_claimed"),
                    (["Haan", "Business band hai", "Pata nahi"], "hardship"), (["Haan", "Bank se paise nahi kate", "Parso tak balance rakh dunga"], "debit_issue")):
    c, out = ria_call(*turns)
    check(f"whole call ends as {want}", c.outcome == want, c.outcome)

# 9. the single-writer save queue: saves arriving together all go in, one at a time; a save made while the file is locked waits its turn
import threading, time as _time, db, store  # noqa: E402

db.EXCEL_PATH = os.path.join(tempfile.mkdtemp(), "queue.xlsx")
book = openpyxl.Workbook()
book.active.title = "enquiries"
book.save(db.EXCEL_PATH)
db.WAIT_S = 120
workers = [threading.Thread(target=db.save_enquiry, args=({"call_id": f"q{i}", "status": "partial"}, ["call_id", "status"])) for i in range(8)]
for w in workers:
    w.start()
for w in workers:
    w.join()
saved = [r[0] for r in openpyxl.load_workbook(db.EXCEL_PATH)["enquiries"].iter_rows(values_only=True)][1:]
check("8 saves at once: all in the store, none lost", sorted(saved) == [f"q{i}" for i in range(8)], saved)
check("8 saves at once: the cache folder is empty afterwards", store.pending(db._cache_dir()) == 0)
real = db._save_book
locked = [True]


def maybe_locked(wb):
    if locked[0]:
        raise PermissionError("open")
    real(wb)


db._save_book, db.WAIT_S = maybe_locked, 0.2
answer = db.save_enquiry({"call_id": "late", "status": "partial"}, ["call_id", "status"])
check("file locked: the save waits in the cache folder", answer.get("queued") and store.pending(db._cache_dir()) == 1, answer)
locked[0] = False
deadline = _time.time() + 60
while store.pending(db._cache_dir()) and _time.time() < deadline:
    _time.sleep(0.1)
check("file free again: the waiting save goes in", "late" in [r[0] for r in openpyxl.load_workbook(db.EXCEL_PATH)["enquiries"].iter_rows(values_only=True)])
db._save_book = real

# 10. calls at the same time never reach each other: the name used while translating stays with its own call
import i18n  # noqa: E402

sys.setswitchinterval(1e-6)                      # switch between calls very often, as a busy server would
people = [("आशा", "Asha"), ("रवि", "Ravi"), ("सुनीता", "Sunita"), ("इमरान", "Imran"), ("मीना", "Meena"), ("करण", "Karan")]
crossed = []


def translate(me):
    hindi, mine = people[me]
    for i in range(200):
        out = i18n.localize(f"ठीक है जी, आपका नाम बदलकर {hindi} कर दिया है।", "en", mine)
        if any(other in out for _h, other in people if other != mine):
            crossed.append(out)


workers = [threading.Thread(target=translate, args=(n,)) for n in range(len(people))]
for w in workers:
    w.start()
for w in workers:
    w.join()
sys.setswitchinterval(0.005)
check("translated calls at once never use another caller's name", not crossed, crossed[:2])
server_text = open("server.py", encoding="utf-8").read()
check("a customer number in both the collection and the sales list starts no call", "collection.customer(customer_id) is not None" not in server_text and "sales_topup.customer(customer_id) is not None" in server_text)
check("listening, replying and voice have their own threads", all(p in server_text for p in ("_in_thread(_LISTEN_THREADS", "_in_thread(_REPLY_THREADS", "_in_thread(_VOICE_THREADS"))
      and "asyncio.to_thread(voice.audio_for" not in server_text)
c, out = ria_call("Haan", "Maine to bharti thi.", "Kal online se.")
check("'bhar di thi' heard as 'bharti thi' is still a paid claim", c.outcome == "paid_claimed", c.outcome)

# 11. calling lists from Excel, in a database (made-up people, a throwaway database)
os.environ["CAMPAIGN_DB"] = os.path.join(tempfile.mkdtemp(), "campaigns.db")
import campaigns  # noqa: E402


def sheet_bytes(rows):
    wb = openpyxl.Workbook()
    for row in rows:
        wb.active.append(row)
    buf = _io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


FAKE_1, FAKE_2 = "9" + "0" * 8 + "1", "9" + "0" * 8 + "2"                  # made-up numbers, built here so no phone-like text sits in the file
made = campaigns.create("Test list", "sales", sheet_bytes([["Name", "Mobile"], ["Asha", FAKE_1], ["Ravi", "12345"], ["Asha", FAKE_1], ["Meena", "+91 " + FAKE_2]]))
check("upload: good rows added, bad and repeated rows reported by row number", made["added"] == 2 and made["problem_count"] == 2 and made["problems"][0].startswith("Row 3"), made)
campaigns.block(FAKE_2)
check("a do-not-call number is never handed to a dialer", [r["phone"] for r in campaigns.next_contacts(made["id"], 10)] == [FAKE_1])
check("a number handed out once is not handed out again", campaigns.next_contacts(made["id"], 10) == [])
check("the calling-list pages are limited to this computer", all("_this_pc_only(request)" in server_text.split(route, 1)[-1][:500]
      for route in ("def campaigns_page", "def api_campaigns", "def api_campaign_template", "def api_campaign_export", "def api_campaign_upload", "def api_campaign_block")))

# 12. self-learning from finished calls: never from names or numbers, never anything that ends a call, never a wrong pairing seen in real calls
os.environ["LEARNED_PATH"] = os.path.join(tempfile.mkdtemp(), "learned.json")
import learner  # noqa: E402

learner.PATH = os.environ["LEARNED_PATH"]
for first, again, wrong in (("Teen lakh ka loan chahiye", "loan chahiye teen lakh ka", "busy_callback"), ("Company ke shares kitne ke hain", "company ka interest kitna hai", "interest_rate")):
    lines = [("caller", first), ("agent", flow.UNSURE), ("caller", again), ("agent", __import__("replybank").entry(wrong)["reply"])]
    got = learner.learn([("c1", lines, ""), ("c2", lines, "")])
    check(f"self-learning refuses a wrong pairing: {first}", not got["added"], got)
check("self-learning never uses names or numbers", not learner.teachable("mera naam asha hai", {"asha"}) and not learner.teachable("mera number 98765 hai"))
check("what is learned stays on this computer", "knowledge/learned.json" in open(".gitignore", encoding="utf-8").read())

# 13. she notes details in the background but does not say so (all four languages); an honest "is this saved?" answer stays
import unsaid  # noqa: E402

for said, want in (("जी, 200000 रुपये, नोट कर लिया। लोन किस ज़रूरत के लिए ले रहे हैं आप?", "जी, 200000 रुपये। लोन किस ज़रूरत के लिए ले रहे हैं आप?"), ("जी, व्हीकल लोन नोट कर लिया।", "जी, व्हीकल लोन।"),
                   ("आपका लोन नंबर बता दीजिए, मैं नोट कर लेती हूँ।", "आपका लोन नंबर बता दीजिए।"), ("Noted, 500000 rupees.", "500000 rupees.")):
    check(f"'noted' is not spoken: {said[:40]}", unsaid.clean(said) == want, unsaid.clean(said))
every = list(ask.all_lines()) + collection.all_lines() + [e["reply"] for e in json.load(open("knowledge/reply_bank.json", encoding="utf-8"))["entries"]]
left = [unsaid.clean(t) for t in every if __import__("re").search("नोट(?![िस])", unsaid.clean(t)) and not any(k in t for k in unsaid.KEEP)]
check("no spoken line still says 'noted'", not left, left[:3])
check("no line is left as half a sentence", not any(unsaid.clean(t).rstrip().endswith(",") for t in every))
check("the honest answer about saving the conversation is kept", "सेव की जाती है" in unsaid.clean("जी, आपकी बातचीत की जानकारी नोट और सेव की जाती है ताकि हमारी टीम सही फ़ॉलो-अप कर सके।"))
check("speech goes through the filter", "self._without_heard(unsaid.clean(text))" in open("server.py", encoding="utf-8").read())

# 14. a correction about the running loan said in the same breath, and a worry about it asked together with it
import ask  # noqa: E402

fixed = ask.latest_running_word("Nahi loan nahi chal raha. Haan haan, mera ek loan chal raha hai jo tees hazaar ka hai.")
check("the later word about the running loan counts", fixed == "Haan haan, mera ek loan chal raha hai jo tees hazaar ka hai.", fixed)
for same in ("Nahi loan nahi chal raha.", "Haan ek loan chal raha hai.", "Nahi, abhi koi loan nahi chal raha. Mera business hai."):
    check(f"one word about the running loan is left alone: {same[:30]}", ask.latest_running_word(same) == same)
check("a worry about the running loan is seen", ask.running_loan_worry("Lekin mera abhi ek loan chal raha hai, kuch dikkat bhi na hogi."))
check("a plain running loan is not a worry", not ask.running_loan_worry("Haan mera ek loan chal raha hai."))

# 15. every turn of every call is looked at; unanswered sentences are kept for the owner, without names or numbers
import tempfile  # noqa: E402
import learner  # noqa: E402

learner.OPEN_PATH = os.path.join(tempfile.mkdtemp(), "unanswered.json")
talk = [("agent", "नमस्ते"), ("caller", "gaadi ka beema kaise hoga"), ("agent", "जी, इसकी सही जानकारी हमारी टीम आपको देगी।")]
check("an unanswered sentence is kept once", learner.note_unanswered(talk) == 1 and learner.note_unanswered(talk) == 0)
check("a sentence with a number is not kept", learner.note_unanswered([("caller", "mera 5000 wala hisab"), ("agent", "समझ नहीं आया")]) == 0)
check("the server learns during the call", "self._learn_now()" in open("server.py", encoding="utf-8").read())

# 16. faults from a call: ending words, a purpose that sounds like a question, a day's earning
check("'bas itna kaafi hai' ends the call", ask.wants_to_end("Nahi nahi bas aapke liye itna kaaphi hai."))
check("'itna kaafi hai kya?' does not", not ask.wants_to_end("Kya itna kaafi hai?"))

# 17. suggestions come only from approved answers and are used only after approval
import suggest  # noqa: E402

learner.PATH = os.path.join(tempfile.mkdtemp(), "learned.json")
learner.OPEN_PATH = os.path.join(os.path.dirname(learner.PATH), "unanswered.json")
learner.note_unanswered(talk)
check("invented text is never taken as an answer", suggest.choose("x", lambda p: "rate is 5 percent") == "")
import replybank  # noqa: E402
fit = replybank.entry("why_call")["examples"][0]
check("a fitting approved answer is picked", suggest.choose(fit, lambda p: "why_call") == "why_call")
replybank_match, replybank.match = replybank.match, lambda *a: [{"id": "why_call"}]
suggest.run(lambda p: "why_call")
replybank.match = replybank_match
waiting = suggest.listing()
check("a suggestion waits and nothing is learned yet", waiting and waiting[0]["answer"] == "why_call" and not os.path.exists(learner.PATH))
check("approval teaches it", suggest.decide(waiting[0]["key"], True) and os.path.exists(learner.PATH) and not suggest.listing())

# 18. rural and small-business excuses are heard as money trouble; cash to a person gets the receipt warning
for said, key_ in (("Abhi fasal nahi biki hai", "hardship_ask"), ("Dukaan mein kaam thanda hai", "hardship_ask"), ("Gaadi garage mein khadi hai", "hardship_ask"), ("aapke ladke ko cash de dunga", "pay_branch")):
    c = collection.CollectionCall(collection.customer("ram"))
    c.reply("haan bol raha hoon")
    out = c.reply(said)
    check(f"collection: {said}", c.say[key_].split("।")[0] in out, out)

# 19. collection: disputes, repeat calls, restructuring, cash without receipt, new bank, part payment, a relative
for said, key_ in (("Maine kabhi koi loan liya hi nahi hai", "dispute_noted"), ("din mein 4 baar call aa chuka hai, mera number band karo", "calls_complaint"),
                   ("mujhe 3 mahine ka moratorium de do", "restructure"), ("recovery boy ko cash diya tha, usne raseed nahi di", "agent_ask"),
                   ("Mera purana bank account band ho gaya hai", "new_mandate"), ("abhi sirf 4000 hain, kya main itna jama kar doon", "part_payment"),
                   ("Main unka bhai bol raha hoon", "wrong_person")):
    c = collection.CollectionCall(collection.customer("ram"))
    c.reply("haan bol raha hoon")
    out = c.reply(said)
    check(f"collection: {said[:40]}", out == c.say[key_], out)

# 20. collection: a date change is no promise, a government waiver is no payment; partner, audio and new number
for said, key_ in (("meri EMI ki date 5 se badhakar 15 kar do", "date_change"), ("Sarkar ne loan maaf kar diya hai, main kyun bharun", "govt_waiver"),
                   ("bhai ab apna hissa nahi de raha", "partner_issue"), ("aapki awaaz kat rahi hai", "audio_issue"), ("mera naya number note kar lo", "new_number")):
    c = collection.CollectionCall(collection.customer("ram"))
    c.reply("haan bol raha hoon")
    out = c.reply(said)
    check(f"collection: {said[:40]}", out == c.say[key_], out)

print(f"checks passed: {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
