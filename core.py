"""BriefReady core: processor, evidence checks, approval detector, ledger, brief."""
import re, hashlib

STOP = set("a an the i we you to of for is are be it on in and or that this with will can could should now too some then so just me my our your as at by do does want need like please okay ok yes".split())

def norm(t): return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9₹ ]", " ", t.lower())).strip()
def vid(t): return hashlib.sha1(norm(t).encode()).hexdigest()[:8]   # deterministic version id
def toks(t): return {w for w in norm(t).split() if w not in STOP}

def redact(t):
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[EMAIL]", t)
    return re.sub(r"\+?\d[\d\s-]{8,}\d", "[PHONE]", t)

# ---- Component 1: Conversation processor ----
def parse(text):
    msgs = []
    for line in text.splitlines():
        m = re.match(r"\s*([^:]{1,30}):\s*(.+)", line)
        if not m: continue
        s = m.group(1).strip()
        role = "Client" if re.search("client|customer", s, re.I) else \
               "Developer" if re.search("dev|freelanc|engineer", s, re.I) else None
        if role: msgs.append(dict(id=f"M{len(msgs)+1}", seq=len(msgs)+1, sender=s, role=role, text=m.group(2).strip()))
    return msgs

# ---- Component 3: Approval event detector (rules) ----
def classify(t):
    l = t.lower().strip()
    if l.endswith("?") or re.match(r"(can|could|should|shall|do|does|would) (we|i|you)\b", l): return "Question"
    if re.search(r"\b(if|only if|provided|unless|as long as|depends)\b", l): return "Conditional"
    if re.search(r"(don'?t|do not) (want|need)|no need|not (needed|required)|\bno,|\bdrop (it|that)|\bremove\b|\breject", l): return "Reject"
    if re.search(r"think about it|let'?s see|maybe|later|not sure", l): return "Not an approval"
    if re.search(r"sounds good|i approve|approved|agreed|go ahead|\byes\b|okay,? i('| wi)ll|i('| wi)ll (include|add|implement|do)|i can (implement|add|do)|works for me|confirmed|perfect|\bdeal\b", l): return "Approve"
    if len(toks(l)) <= 2 and re.search(r"\b(fine|ok|okay|alright|hmm|sure|that should work)\b", l): return "Ambiguous"
    return "Other"

PROPOSE = r"enough|must|should|include|add|support|\bneed|\bwant|require|have"
ADD_Q = r"^(can|could) (we|you) (please )?(add|include)\s+"

def clean(t):
    t = re.sub(ADD_Q, "Add ", t.strip(), flags=re.I).strip(" ?.!")
    return t[0].upper() + t[1:] if t else t

# ---- Component 2: evidence verification ----
def verify(req_text, quote, source):
    l1 = quote in source                      # layer 1: quote exists in stored message
    neg = bool(re.search(r"\b(not|no|never)\b|n't", quote.lower()))
    rt, qt = toks(req_text), toks(quote)       # layer 2 (rule fallback; swap in an LLM checker here)
    ratio = len(rt & qt) / max(1, len(rt))
    ev = "Supported" if l1 and ratio >= .6 else "Insufficient"
    return ev, neg

def status(r):
    v = r["vers"][-1]
    if r["rejected"]: return "Rejected"
    if v["ev"] != "Supported" or v["review"]: return "Needs clarification"
    if v["ok"].get("Client") and v["ok"].get("Developer"): return "Committed"
    if any(x["ok"].get("Client") and x["ok"].get("Developer") for x in r["vers"][:-1]) or r["change"]: return "Change pending"
    if v["ok"].get("Client"): return "Client-approved"
    if v["ok"].get("Developer"): return "Developer-approved"
    return "Proposed"

def analyze(text, redact_on=False):
    if redact_on: text = redact(text)
    msgs, reqs, ledger, review = parse(text), [], [], []
    focus = None

    def ev(kind, actor, r, m, note=""):
        ledger.append(dict(id=f"E{len(ledger)+1}", type=kind, actor=actor, req=r["id"] if r else None,
                           version=r["vers"][-1]["vid"] if r else None, msg=m["id"], note=note))

    def target(t):
        best, score = None, 0
        for r in reqs:
            s = len(toks(t) & toks(r["vers"][-1]["text"]))
            if s > score: best, score = r, s
        if best: return best
        return focus if len(toks(t)) <= 2 else None

    def propose(m):
        txt = clean(m["text"])
        for r in reqs:
            a, b = toks(txt), toks(r["vers"][-1]["text"])
            if a and b and len(a & b) / min(len(a), len(b)) >= .6:
                if vid(txt) != r["vers"][-1]["vid"]:
                    e, n = verify(txt, m["text"], m["text"])
                    r["vers"].append(dict(vid=vid(txt), text=txt, msg=m["id"], ok={}, ev=e, review=n))
                    ev("NewVersion", m["role"], r, m, "text changed -> fresh approval needed")
                return r
        e, n = verify(txt, m["text"], m["text"])
        r = dict(id=f"R{len(reqs)+1}", rejected=False, change=any(status(x) == "Committed" for x in reqs),
                 vers=[dict(vid=vid(txt), text=txt, msg=m["id"], ok={}, ev=e, review=n)])
        reqs.append(r); ev("Propose", m["role"], r, m, f"quote={m['id']}")
        return r

    for m in msgs:
        c, a, t = classify(m["text"]), m["role"], m["text"]
        if c in ("Approve", "Conditional", "Ambiguous", "Reject"):
            r = target(t)
            if r is None:
                if c == "Reject":
                    r = propose(dict(m, text=re.sub(r"(?i)^no,?\s*|i (don'?t|do not) (want|need)\s*", "", t)))
                    r["rejected"] = True; ev("Reject", a, r, m, "excluded"); focus = r
                else:
                    review.append(dict(msg=m["id"], text=t, why=f"{c}: no clear target")); ev(c, a, None, m, "no target")
                continue
            focus = r; ev(c, a, r, m)
            if c == "Approve": r["vers"][-1]["ok"][a] = True
            elif c == "Reject":
                if status(r) == "Committed": review.append(dict(msg=m["id"], text=t, why="Reject after commit: treat as change request"))
                else: r["rejected"] = True
            else: review.append(dict(msg=m["id"], text=t, why=f"{c}: needs human review ({r['id']})"))
        elif c == "Question":
            ev("Question", a, None, m)
            if re.match(ADD_Q, t.strip(), re.I): focus = propose(m)
        elif c == "Not an approval": ev("Not an approval", a, None, m)
        elif re.search(PROPOSE, t, re.I): focus = propose(m)

    for r in reqs: r["status"] = status(r)
    return dict(messages=msgs, reqs=reqs, ledger=ledger, review=review, brief=brief(reqs))

# ---- Component 4: fixed-template brief (no free LLM writing) ----
def brief(reqs):
    b = {"Committed": [], "Proposed": [], "Needs clarification": [], "Excluded": [], "Suggested": []}
    for r in reqs:
        s, v = r["status"], r["vers"][-1]
        if s == "Committed": b["Committed"].append(f"{v['text']} (v{v['vid']})")
        elif s == "Rejected": b["Excluded"].append(f"{v['text']} (rejected)")
        elif s == "Needs clarification": b["Needs clarification"].append(v["text"])
        else:
            for x in r["vers"][:-1]:
                if x["ok"].get("Client") and x["ok"].get("Developer"): b["Committed"].append(f"{x['text']} (v{x['vid']})")
            b["Proposed"].append(f"{v['text']} [{s}, v{v['vid']}]")
    return b
