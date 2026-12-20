# BriefReady (prototype)
prototype link: https://briefready-77ox.onrender.com
Turns a pasted client–developer chat into a project brief where only requirements
**approved by both parties for the same version** are Committed.

## Run
    python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
    pip install -r requirements.txt
    python app.py          # open http://127.0.0.1:5000
    pytest                 # run tests

## Files
- `core.py` – conversation processor, evidence checks (Layer 1 + rule-based Layer 2), approval detector (6 event types), hash-based version binding, lifecycle, append-only ledger, fixed-template brief
- `app.py` – Flask + SQLite (saved runs, one-click delete)
- `tests/test_core.py` – commitment-rule tests

## Honest limitations (disclose these)
- Approval detection and Layer 2 evidence checking are **rule-based**; no LLM is called. Add an LLM in `classify()` and `verify()` (validate output with Pydantic) for the full hybrid pipeline, and use a different model for Layer 2.
- Roles come from your sender labels; identity is not authenticated. English only, text only.
- Clarification questions, spaCy, annotation, baselines and the evaluation scripts from the plan are not included.
