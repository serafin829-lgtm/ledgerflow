import os
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from agent import LedgerFlowAgent, run_guardrails

with tempfile.TemporaryDirectory() as td:
    db = os.path.join(td, "chaos.db")
    invoice = {
        "invoice_number": "INV-UNSEEN-901",
        "customer_name": "Helios Solar GmbH",
        "customer_email": "finance@helios-solar.example",
        "amount_due": 12400.50,
        "amount_paid": 2400.50,
        "currency": "EUR",
        "due_date": "2026-11-01",
    }

    # 1. Start agent and STOP IT HALFWAY (exact Future AGI Track 01 judge test)
    a1 = LedgerFlowAgent(db)
    mid = a1.run_job("job-901", invoice, stop_after_step="LEDGER_RECONCILE")
    assert mid["status"] == "INTERRUPTED"
    assert mid["current_step_idx"] == 2
    assert mid["state"]["balance"] == 10000.00

    # 2. Boot a brand-new agent instance after crash and RESUME
    a2 = LedgerFlowAgent(db)
    final = a2.run_job("job-901")
    assert final["status"] == "COMPLETED"
    assert final["current_step_idx"] == 5
    assert final["state"]["final_eval"]["overall"] >= 0.95

    # 3. Verify idempotency: running again sends ZERO duplicate outbox messages
    a2.run_job("job-901")
    dash = a2.get_dashboard_data()
    assert dash["outbox_count"] == 1
    assert len(dash["spans"]) == 5

    # 4. Negative guardrail test: hallucinated amount + threat must be BLOCKED
    ok, viols = run_guardrails("Pay 99999.00 EUR or we will arrest you and give 25% discount.", 10000.00, "bad-email")
    assert ok is False
    assert len(viols) == 4

print("ALL LEDGERFLOW FUTURE AGI TESTS PASSED (4/4 — including Kill & Resume Chaos Test!)")
