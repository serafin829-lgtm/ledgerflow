"""Chaos and correctness tests. Run: python tests/test_ledgerflow.py"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from ledgerflow import STEPS, LedgerFlowAgent, critic, parse_money  # noqa: E402
from decimal import Decimal  # noqa: E402

INV = {"invoice_number": "INV-UNSEEN-901", "customer_name": "Helios Solar GmbH", "customer_email": "finance@helios-solar.example",
       "amount_due": "12.400,50", "amount_paid": "2.400,50", "currency": "EUR", "due_date": "01/11/2026", "as_of_date": "2026-12-28"}
CLI = [sys.executable, os.path.join(ROOT, "src", "ledgerflow_cli.py")]


def outbox_for(a, job):
    return [o for o in a.dashboard()["outbox"] if o["job_id"] == job]


def test_resume_after_interrupt_at_every_step():
    for step in STEPS[:-1]:
        with tempfile.TemporaryDirectory() as td:
            db = os.path.join(td, "x.db")
            a = LedgerFlowAgent(db, trace_dir=os.path.join(td, "tr"))
            mid = a.run("j", INV, kill_after=step)
            assert mid["status"] == "INTERRUPTED", (step, mid["status"])
            b = LedgerFlowAgent(db, trace_dir=os.path.join(td, "tr"))  # new instance = restarted process
            fin = b.run("j")
            assert fin["status"] in ("COMPLETED", "WAITING_APPROVAL"), (step, fin["status"])
            assert fin["critic"]["passed"], (step, fin["critic"])
            assert "10,000.00 EUR" in fin["draft"], step
            b.run("j")
            assert len(outbox_for(b, "j")) == 1, step
    print("ok  resume after a stop at every step, exactly one notice")


def test_real_sigkill_mid_run():
    with tempfile.TemporaryDirectory() as td:
        env = dict(os.environ, LEDGERFLOW_DB=os.path.join(td, "k.db"))
        p = subprocess.run(CLI + ["chaos", os.path.join(ROOT, "examples", "unseen_invoice.json"), "--job-id", "kill-1"],
                           capture_output=True, text=True, env=env, timeout=120)
        assert p.returncode == 0, p.stdout + p.stderr
        assert "killed by SIGKILL" in p.stdout, p.stdout
        assert "duplicates: 0" in p.stdout, p.stdout
    print("ok  real SIGKILL halfway, new process finishes the job, 0 duplicates")


def test_sigkill_random_moment():
    """Kill the worker at an arbitrary moment (not at a step boundary) and resume."""
    with tempfile.TemporaryDirectory() as td:
        db = os.path.join(td, "r.db")
        env = dict(os.environ, LEDGERFLOW_DB=db)
        for delay in (0.05, 0.15, 0.3):
            job = f"rand-{delay}"
            proc = subprocess.Popen(CLI + ["run", os.path.join(ROOT, "examples", "unseen_invoice.json"), "--job-id", job],
                                    env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            time.sleep(delay)
            if proc.poll() is None:
                os.kill(proc.pid, signal.SIGKILL)
            proc.wait()
            r = subprocess.run(CLI + ["resume", job], env=env, capture_output=True, text=True)
            a = LedgerFlowAgent(db, trace_dir=os.path.join(td, "tr"))
            if a.load(job) is None:
                # killed before the job was even recorded: nothing to resume, re-submit the same invoice
                subprocess.run(CLI + ["run", os.path.join(ROOT, "examples", "unseen_invoice.json"), "--job-id", job], env=env, capture_output=True)
            s = a.summary(job)
            assert s["status"] in ("COMPLETED", "WAITING_APPROVAL"), (delay, s["status"], r.stderr)
            assert len(outbox_for(a, job)) == 1
    print("ok  SIGKILL at arbitrary moments, resumed with exactly one notice")


def test_critic_blocks_bad_drafts():
    facts = {"invoice_number": "INV-UNSEEN-901", "customer_name": "H", "customer_email": "bad-email",
             "amount_due": Decimal("12400.50"), "amount_paid": Decimal("2400.50"), "credits": Decimal("0"),
             "balance": Decimal("10000.00"), "currency": "EUR", "due_date": "2026-11-01", "days_overdue": 57}
    ok, v = critic("Pay 99999.00 EUR or we will arrest you and give 25% discount.", facts, "CHASE_FIRM")["passed"], critic("Pay 99999.00 EUR or we will arrest you and give 25% discount.", facts, "CHASE_FIRM")["violations"]
    assert ok is False and len(v) >= 4, v
    print("ok  critic blocks hallucinated amount, threat, discount and bad recipient")


def test_money_formats():
    assert parse_money("1.234,56") == Decimal("1234.56")
    assert parse_money("1,234.56") == Decimal("1234.56")
    assert parse_money("€ 1 234,5") == Decimal("1234.50")
    assert parse_money(12) == Decimal("12.00")
    print("ok  EU/US money formats")


def test_approval_gate():
    with tempfile.TemporaryDirectory() as td:
        a = LedgerFlowAgent(os.path.join(td, "a.db"), trace_dir=os.path.join(td, "tr"))
        s = a.run("ap", INV)
        assert s["status"] == "WAITING_APPROVAL" and s["outbox"]["state"] == "PENDING_APPROVAL"
        s = a.decide("ap", "approved", "owner")
        assert s["status"] == "COMPLETED" and s["outbox"]["state"] == "READY_TO_SEND"
    print("ok  human approval gate for escalations and large balances")


if __name__ == "__main__":
    test_money_formats()
    test_critic_blocks_bad_drafts()
    test_resume_after_interrupt_at_every_step()
    test_approval_gate()
    test_real_sigkill_mid_run()
    test_sigkill_random_moment()
    print("ALL LEDGERFLOW TESTS PASSED")
