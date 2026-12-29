#!/usr/bin/env python3
"""LedgerFlow command line.

  python -m ledgerflow run invoice.json [--job-id ID] [--kill-after STEP] [--crash]
  python -m ledgerflow resume JOB_ID
  python -m ledgerflow chaos invoice.json [--kill-after STEP]   # real SIGKILL mid-run, then resume in a new process
  python -m ledgerflow show JOB_ID
  python -m ledgerflow approve JOB_ID | reject JOB_ID
  python -m ledgerflow serve [--port 18907]
  python -m ledgerflow eval
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ledgerflow import STEPS, LedgerFlowAgent  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB = os.environ.get("LEDGERFLOW_DB", os.path.join(ROOT, "data", "ledgerflow.db"))


def agent() -> LedgerFlowAgent:
    return LedgerFlowAgent(DB)


def load_invoice(path: str) -> dict:
    if path == "-":
        return json.load(sys.stdin)
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def out(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def brief(s: dict) -> dict:
    return {k: s.get(k) for k in ("job_id", "status", "next_step_idx", "attempts", "action", "plan_reason",
                                  "drafter", "draft", "critic", "repairs", "evals", "approval_required",
                                  "approval_reasons", "outbox")}


def cmd_chaos(args) -> int:
    """Spawn a worker process, let it checkpoint, SIGKILL it, then resume in a fresh process."""
    invoice = load_invoice(args.invoice)
    job_id = args.job_id or f"chaos-{int(time.time())}"
    kill_after = args.kill_after
    print(f"[chaos] job {job_id}: starting worker process, it will be SIGKILLed right after {kill_after} is checkpointed")
    env = dict(os.environ, LEDGERFLOW_HOLD_AFTER_CHECKPOINT="1")
    proc = subprocess.Popen([sys.executable, os.path.abspath(__file__), "run", args.invoice, "--job-id", job_id,
                             "--kill-after", kill_after, "--hold"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    a = agent()
    deadline = time.time() + 60
    killed_at = None
    while time.time() < deadline:
        j = a.load(job_id)
        if j and j["next_step_idx"] > STEPS.index(kill_after):
            time.sleep(0.2)
            proc.kill()  # SIGKILL: no cleanup, no flush handlers
            killed_at = j["next_step_idx"]
            break
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    rc = proc.wait()
    print(f"[chaos] worker pid {proc.pid} exited with code {rc} ({'killed by SIGKILL' if rc == -9 else 'not killed'})")
    j = a.load(job_id)
    print(f"[chaos] durable state after the crash: status={j['status']} next_step={STEPS[j['next_step_idx']] if j['next_step_idx'] < len(STEPS) else 'DONE'}")
    print("[chaos] restarting in a NEW process...")
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "resume", job_id], capture_output=True, text=True)
    print(r.stdout)
    if r.returncode:
        print(r.stderr)
    s = agent().summary(job_id)
    n_out = len([o for o in agent().dashboard()["outbox"] if o["job_id"] == job_id])
    rerun = subprocess.run([sys.executable, os.path.abspath(__file__), "resume", job_id], capture_output=True, text=True)
    n_out2 = len([o for o in agent().dashboard()["outbox"] if o["job_id"] == job_id])
    print(f"[chaos] result: status={s['status']} · outbox entries for this job: {n_out} · after re-running again: {n_out2} (duplicates: {max(0, n_out2 - 1)})")
    print("[chaos] journal:")
    for e in s["journal"]:
        print(f"   {e['timestamp']}  pid={e['pid']}  attempt={e['attempt']}  {e['step']:<18} {e['status']}")
    return 0 if killed_at is not None and s["status"] in ("COMPLETED", "WAITING_APPROVAL", "NEEDS_HUMAN") and n_out2 <= 1 else 1


def main() -> int:
    p = argparse.ArgumentParser(prog="ledgerflow")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run"); r.add_argument("invoice"); r.add_argument("--job-id"); r.add_argument("--kill-after", choices=STEPS); r.add_argument("--hold", action="store_true")
    rs = sub.add_parser("resume"); rs.add_argument("job_id")
    c = sub.add_parser("chaos"); c.add_argument("invoice"); c.add_argument("--job-id"); c.add_argument("--kill-after", default="LEDGER_RECONCILE", choices=STEPS[:-1])
    sh = sub.add_parser("show"); sh.add_argument("job_id")
    ap = sub.add_parser("approve"); ap.add_argument("job_id")
    rj = sub.add_parser("reject"); rj.add_argument("job_id")
    sv = sub.add_parser("serve"); sv.add_argument("--port", type=int, default=int(os.environ.get("PORT", "18907"))); sv.add_argument("--host", default="127.0.0.1")
    sub.add_parser("eval")
    sub.add_parser("steps")
    args = p.parse_args()

    if args.cmd == "run":
        inv = load_invoice(args.invoice)
        job_id = args.job_id or f"job-{inv.get('invoice_number', int(time.time()))}"
        a = agent()
        if args.kill_after and args.hold:
            a.submit(job_id, inv)
            # checkpoint, then hold until the parent kills us
            orig = a._journal
            def hold_journal(jid, step, status, *rest):
                orig(jid, step, status, *rest)
            s = a.run(job_id, kill_after=args.kill_after, kill_mode="simulate")
            print(json.dumps({"status": s["status"]}), flush=True)
            while True:
                time.sleep(1)
        s = a.run(job_id, inv, kill_after=args.kill_after)
        out(brief(s))
        return 0
    if args.cmd == "resume":
        out(brief(agent().run(args.job_id)))
        return 0
    if args.cmd == "chaos":
        return cmd_chaos(args)
    if args.cmd == "show":
        out(agent().summary(args.job_id))
        return 0
    if args.cmd in ("approve", "reject"):
        out(brief(agent().decide(args.job_id, "approved" if args.cmd == "approve" else "rejected")))
        return 0
    if args.cmd == "serve":
        from server import serve
        serve(args.host, args.port, DB)
        return 0
    if args.cmd == "eval":
        from eval_suite import main as eval_main
        return eval_main()
    if args.cmd == "steps":
        print("\n".join(STEPS))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
