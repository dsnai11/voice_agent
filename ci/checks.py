"""Checks that GitHub runs on every push. They use only files in this repository and made-up callers:
no recordings, no saved calls, no AI model, no voice, no passwords or keys.

Run from the repository folder:   python ci/checks.py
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
for line in ("Meri EMI ke baare mein baat karni hai.", "Loan ke baare mein interest rate kitna hai poochna hai."):
    check(f"not plain loan talk: {line}", not ask.wants_loan_talk(line))

print(f"checks passed: {sum(results)}/{len(results)}")
sys.exit(0 if all(results) else 1)
