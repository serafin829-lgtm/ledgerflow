"""LedgerFlow web console (standard library only)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ledgerflow import STEPS, LedgerFlowAgent  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
CLI = str(Path(__file__).resolve().parent / "ledgerflow_cli.py")


def serve(host: str, port: int, db: str) -> None:
    agent = LedgerFlowAgent(db)

    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(PUBLIC), **k)

        def log_message(self, fmt, *args):
            pass

        def _json(self, code, payload):
            body = json.dumps(payload, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length", "0"))
            return json.loads(self.rfile.read(n).decode() or "{}") if n else {}

        def do_GET(self):
            if self.path == "/api/state":
                d = agent.dashboard()
                d["steps"] = STEPS
                return self._json(200, d)
            if self.path == "/api/traces":
                p = Path(db).resolve().parent / "traces" / "traceai_spans.jsonl"
                spans = []
                if p.exists():
                    for line in p.read_text(encoding="utf-8").splitlines()[-400:]:
                        try:
                            spans.append(json.loads(line))
                        except json.JSONDecodeError:
                            pass
                return self._json(200, {"spans": spans, "mode": agent.tracer.mode})
            if self.path == "/api/eval":
                p = ROOT / "eval" / "results.json"
                return self._json(200, json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"summary": None})
            if self.path.startswith("/examples/"):
                p = ROOT / "examples" / Path(self.path).name
                if p.exists():
                    return self._json(200, json.loads(p.read_text(encoding="utf-8")))
            if self.path == "/api/cases":
                p = ROOT / "eval" / "cases.json"
                return self._json(200, json.loads(p.read_text(encoding="utf-8")))
            return super().do_GET()

        def do_POST(self):
            try:
                data = self._body()
                if self.path == "/api/run":
                    inv = data.get("invoice")
                    if isinstance(inv, str):
                        inv = json.loads(inv)
                    job = data.get("job_id") or f"job-{int(time.time()*1000)}"
                    stop = data.get("stop_after") or None
                    s = agent.run(job, inv, kill_after=stop)
                    return self._json(200, agent.summary(job))
                if self.path == "/api/resume":
                    job = data["job_id"]
                    agent.run(job)
                    return self._json(200, agent.summary(job))
                if self.path == "/api/decide":
                    return self._json(200, agent.decide(data["job_id"], data["decision"], data.get("by", "owner")))
                if self.path == "/api/chaos":
                    inv = data.get("invoice")
                    if isinstance(inv, str):
                        inv = json.loads(inv)
                    job = data.get("job_id") or f"chaos-{int(time.time()*1000)}"
                    tmp = Path(db).resolve().parent / f"{job}.json"
                    tmp.write_text(json.dumps(inv), encoding="utf-8")
                    env = dict(os.environ, LEDGERFLOW_DB=db)
                    p = subprocess.run([sys.executable, CLI, "chaos", str(tmp), "--job-id", job, "--kill-after",
                                        data.get("kill_after") or "LEDGER_RECONCILE"], capture_output=True, text=True, env=env, timeout=120)
                    tmp.unlink(missing_ok=True)
                    if agent.load(job) is None:
                        return self._json(500, {"error": "chaos worker did not record the job", "log": p.stdout, "stderr": p.stderr[-2000:]})
                    s = agent.summary(job)
                    s["chaos_log"] = p.stdout
                    s["chaos_ok"] = p.returncode == 0
                    return self._json(200, s)
                return self._json(404, {"error": "not found"})
            except Exception as exc:
                return self._json(400, {"error": f"{type(exc).__name__}: {exc}"})

    print(f"LedgerFlow console → http://{host}:{port}  (traceAI: {agent.tracer.mode})", flush=True)
    ThreadingHTTPServer((host, port), H).serve_forever()


if __name__ == "__main__":
    serve("127.0.0.1", int(os.getenv("PORT", "18907")), os.getenv("LEDGERFLOW_DB", str(ROOT / "data" / "ledgerflow.db")))
