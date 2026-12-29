# Future AGI Hacks — submission text (LedgerFlow)

**Project name:** LedgerFlow — crash-resilient invoice & collections agent

**Problem statement:** Problem 01 · Real business problems

**Track:** Track 01 · Best agent for a real job

**Tagline:** Give it a new invoice, kill it halfway, and it still finishes the job — once, correctly, and without making anything up.

## The problem you solved

Small businesses lose cash to unpaid invoices because follow-ups are manual and inconsistent, and the costly mistakes are specific: chasing the full amount of a partly paid invoice, chasing disputed or settled invoices, sending the same reminder twice after a crash or retry, or writing reminders with invented fees, discounts or threats. LedgerFlow runs that job end to end for a 1–50 person business. It reads any invoice export (EU or US number formats, different field names, payments as a list, credit notes), reconciles the outstanding balance, chooses the action (polite, firm or escalated reminder; close if paid; hold if disputed; no reminder if not due; human if data is missing), writes the notice, checks its own draft against the ledger, and queues exactly one notice. A person approves escalations, large balances, incomplete data and anything suspicious before release.

## Stack

Python standard library (durable SQLite WAL journal, idempotent outbox, web console), Future AGI traceAI (fi-instrumentation-otel) for step-by-step traces, Future AGI Agent Learning Kit (fi.alk.evals) for faithfulness and contains evals, optional OpenAI-compatible LLM drafter with a deterministic grounded fallback. MIT license.

## How your agent avoids hallucinating

LedgerFlow separates writing from checking. The notice is written either by a deterministic grounded writer or by an optional LLM that only sees ledger facts, with customer notes treated as untrusted and stripped of embedded instructions. An independent critic then compares every amount, invoice reference and currency in the draft with the reconciled ledger and rejects threats, invented fees, unauthorised discounts and bank details. A draft that fails is rewritten with the critic's feedback or replaced by the grounded writer; if the input is incomplete, the agent does not guess and routes the job to a person. Future AGI faithfulness and contains evals score every draft, and every step is traced with traceAI.

## Future AGI traces and evals (bonus)

- Trace of a full run, step by step: screenshots/03_traceai.png (raw spans: data/traces/traceai_spans.jsonl after running).
- Evals on a 14-invoice unseen test set plus 8 adversarial probes: eval/RESULTS.md, screenshots/04_eval_suite.png.
- One fix driven by evals: the local Future AGI faithfulness eval passed drafts that quoted the invoice total instead of the outstanding balance, used the wrong currency, or contained bank details (5/8 probes correct). We added a ledger-grounded critic (8/8) and made it the gate that blocks or repairs drafts. Baseline v1: 9/14 cases; v2: 14/14.

## Links

- Public repo: PENDING (to be published at https://github.com/serafin829-lgtm/ledgerflow-future-agi)
- Demo video (≤ 3 min): PENDING
- Built before 15 December: nothing; all work started after the problem statements were released.
