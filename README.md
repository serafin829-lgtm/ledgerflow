# LedgerFlow — crash-resilient invoice & collections agent

**Future AGI Hacks · Problem 01: Real business problems · Track 01: Best agent for a real job**

> Track 01 test: *"Judges give it a new task live, then stop it halfway. You win if: it still finishes the job."*

LedgerFlow chases unpaid invoices for a small business: it reads any invoice export, reconciles the ledger, decides the right action, writes the reminder, checks its own draft against the ledger, asks a human before anything risky, and queues exactly one notice. Kill the process at any step and a new process resumes from the last checkpoint and finishes the job, with **zero duplicate notices**.

![LedgerFlow console after a SIGKILL mid-run](screenshots/02_kill_resume.png)

## Why it matters (real problem, real value)

Small businesses lose cash to unpaid invoices because follow-ups are manual, late and inconsistent. The expensive failures are specific: chasing an invoice that was already partly paid for the full amount, chasing a disputed or settled invoice, sending a reminder twice after a crash or retry, or writing something aggressive or invented (fees, discounts, threats). LedgerFlow is built around those failures.

- **Who:** owner or finance person in a 1–50 person business.
- **What it does alone:** read, reconcile, decide, draft, self-check, queue.
- **What needs a human:** escalations (>45 days), balances ≥ 10,000, incomplete data, prompt injection in customer notes, and releasing any notice that needs approval.

## Quick start (no API key needed)

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt          # Future AGI traceAI + Agent Learning Kit

python tests/test_ledgerflow.py          # chaos + correctness tests
python src/ledgerflow_cli.py eval        # 14 unseen invoices + adversarial probes -> eval/RESULTS.md

# the live judge test, for real: SIGKILL halfway, resume in a new process
python src/ledgerflow_cli.py chaos examples/unseen_invoice.json

# web console
python src/ledgerflow_cli.py serve       # open http://127.0.0.1:18907
```

Other commands:

```bash
python src/ledgerflow_cli.py run path/to/invoice.json --job-id judge-1
python src/ledgerflow_cli.py run path/to/invoice.json --job-id judge-1 --kill-after DRAFT_NOTICE
python src/ledgerflow_cli.py resume judge-1
python src/ledgerflow_cli.py show judge-1
python src/ledgerflow_cli.py approve judge-1
```

Optional LLM drafter: set `LLM_API_KEY` (or `OPENAI_API_KEY`), optionally `LLM_BASE_URL` and `LLM_MODEL` for any OpenAI-compatible endpoint. Without a key the grounded writer drafts the notice. Either way the critic checks the result, and a rejected LLM draft is rewritten with the critic's feedback or replaced by the grounded writer.

Optional Future AGI cloud traces: set `FI_API_KEY` and `FI_SECRET_KEY`. Without keys, traceAI still records every span to `data/traces/traceai_spans.jsonl`.

## How it survives being stopped

| Step | Agent | What is checkpointed |
|---|---|---|
| 1 INTAKE_VALIDATE | intake-agent | normalised fields, EU/US money formats, aliases from other exports, injection flags |
| 2 LEDGER_RECONCILE | ledger-agent | balance = due − paid − credits, days overdue |
| 3 PLAN_ACTION | planner-agent | chase tier / close paid / hold dispute / not due / needs human |
| 4 DRAFT_NOTICE | drafter-agent | draft + drafter used |
| 5 CRITIC_GUARD_EVAL | critic-agent | violations, repairs, Future AGI eval scores |
| 6 APPROVAL_GATE | approval-gate | whether a human must approve, and why |
| 7 QUEUE_OUTBOX | outbox-agent | one notice, keyed by `job:invoice:action` (idempotent) |

- SQLite in WAL mode, autocommit, each step's result and the next step index are committed **before** the next step starts.
- On restart the job loads its `next_step_idx` and continues there. Completed steps never run again.
- The outbox insert is `INSERT OR IGNORE` on an idempotency key, so retries and resumes cannot create a second notice.
- `chaos` starts a worker process, waits until the chosen step is checkpointed, sends **SIGKILL** (no cleanup handlers), then resumes in a brand-new process and prints the journal with the PID of each process.

## How it avoids hallucinating

The drafter is never trusted. The critic checks every draft against the ledger:

1. the outstanding balance is stated exactly, and every amount in the text exists in the ledger;
2. the invoice reference and currency match;
3. no threats or legal intimidation, no invented fees or interest, no discount above 10 %, no bank details;
4. no instruction smuggled in through customer notes is followed;
5. the recipient email is valid; paid invoices are never chased.

Missing or unreadable data never becomes a guess: the job ends as `NEEDS_HUMAN`.

## Future AGI usage (bonus)

- **traceAI** (`fi-instrumentation-otel`): one agent span per run, one tool span per step, with inputs, outputs, attempt and job id. See `screenshots/03_traceai.png`.
- **Agent Learning Kit evals** (`fi.alk.evals`): faithfulness and contains on every draft, stored with the job. See `screenshots/08_evals.png`.
- **One thing we fixed because the evals showed it:** the local faithfulness eval passed drafts that quoted the invoice total instead of the outstanding balance, used the wrong currency, or contained bank details (5/8 adversarial probes correct). We added the ledger critic, which is correct on 8/8, and made it the gate that blocks or repairs a draft. Details in [`eval/RESULTS.md`](eval/RESULTS.md).
- Measured improvement: baseline drafter v1 passed **9/14** unseen cases; v2 with balance reconciliation + critic passes **14/14**.

## Results

See [`eval/RESULTS.md`](eval/RESULTS.md). Tests: `python tests/test_ledgerflow.py` → resume after a stop at every step, real SIGKILL halfway, SIGKILL at arbitrary moments, approval gate, critic, money formats.

## How the agent avoids hallucinating (one paragraph)

LedgerFlow separates writing from checking. The notice is written either by a deterministic grounded writer or by an optional LLM that only sees ledger facts, with customer notes marked as untrusted and stripped of embedded instructions. An independent critic then compares every amount, invoice reference and currency in the draft with the reconciled ledger, and rejects threats, invented fees, unauthorised discounts and bank details. A draft that fails is rewritten with the critic's feedback or replaced by the grounded writer; if the input itself is incomplete or contradictory, the agent does not guess and routes the job to a person. Future AGI faithfulness and contains evals score every draft, and the trace of each step is recorded with traceAI.

## Stack

Python 3.10+ standard library (http.server, sqlite3), Future AGI traceAI (`fi-instrumentation-otel`), Future AGI Agent Learning Kit (`agent-learning-kit`), optional OpenAI-compatible LLM. No front-end build step.

## License

MIT
