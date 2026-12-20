import sys, os; sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
from core import analyze, classify, vid

BASE = """Client: I need a shopping website.
Developer: Should I include payment?
Client: Cash on delivery is enough for now.
Developer: Okay, I will include cash on delivery.
Client: Sounds good."""

def test_mutual_approval_commits():
    r = analyze(BASE)
    assert any("Cash on delivery" in x for x in r["brief"]["Committed"])

def test_silence_is_not_approval():
    r = analyze("Client: Cash on delivery is enough for now.")
    assert not r["brief"]["Committed"]

def test_single_party_not_committed():
    r = analyze("Client: Cash on delivery is enough.\nClient: Sounds good.")
    assert not r["brief"]["Committed"]

def test_new_version_needs_fresh_approval():
    r = analyze(BASE + "\nClient: Can we add UPI payment too?")
    assert any("UPI" in x for x in r["brief"]["Proposed"])
    assert not any("UPI" in x for x in r["brief"]["Committed"])

def test_conditional_goes_to_review():
    r = analyze("Client: Cash on delivery is enough.\nClient: Okay, if the price stays below 10000.")
    assert r["review"] and not r["brief"]["Committed"]

def test_reject_excludes():
    r = analyze("Client: No, I don't want online payment.")
    assert r["brief"]["Excluded"]

def test_classifier_and_version_hash():
    assert classify("Can we add UPI payment?") == "Question"
    assert classify("Fine.") == "Ambiguous"
    assert vid("Cash on delivery only.") != vid("Cash on delivery and UPI.")
