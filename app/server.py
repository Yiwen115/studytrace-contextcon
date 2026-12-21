"""StudyTrace demo server. Run: python3 app/server.py  (port 8765)

No third-party packages and no paid APIs. With MEKO_API_KEY +
MEKO_DATAPACK_ID set, memory lives in a Meko datapack; otherwise a local
JSON file is used so judges can run it offline.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from studytrace import CONCEPT, CONCEPTS, StudyTrace, make_memory

ROOT = Path(__file__).resolve().parent.parent
APP = StudyTrace(make_memory(ROOT / "data"))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep demo output clean
        pass

    def _send(self, body: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, status: int = 200):
        self._send(json.dumps(obj, ensure_ascii=False).encode(),
                   "application/json; charset=utf-8", status)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send((ROOT / "app" / "index.html").read_bytes(),
                       "text/html; charset=utf-8")
        elif self.path == "/api/state":
            self._json(APP.state())
        elif self.path == "/api/benchmark":
            bench_file = ROOT / "data" / "benchmark.json"
            if bench_file.exists():
                self._send(bench_file.read_bytes(),
                           "application/json; charset=utf-8")
            else:
                import benchmark
                self._json(benchmark.run())
        elif self.path == "/api/verify":
            self._json(APP.verify_chain())
        elif self.path == "/api/report":
            self._send(APP.report_markdown().encode(),
                       "text/markdown; charset=utf-8")
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json({"error": "invalid JSON"}, 400)
        try:
            if self.path == "/api/session":
                learner = str(payload.get("learner", "Mia"))[:40]
                concept = payload.get("concept", CONCEPT)
                if concept not in CONCEPTS:
                    return self._json({"error": "bad concept"}, 400)
                default_answer = next(iter(CONCEPTS[concept]["answers"]))
                answer = payload.get("answer", default_answer)
                feedback = payload.get("feedback", "still_confused")
                if answer not in CONCEPTS[concept]["answers"]:
                    return self._json({"error": "bad answer"}, 400)
                if feedback not in ("still_confused", "understood"):
                    return self._json({"error": "bad feedback"}, 400)
                self._json(APP.run_session(learner, answer, feedback, concept))
            elif self.path == "/api/promote":
                if payload.get("consent") is not True:
                    return self._json(
                        {"error": "learner consent is required"}, 400)
                concept = payload.get("concept")
                if concept is not None and concept not in CONCEPTS:
                    return self._json({"error": "bad concept"}, 400)
                self._json(APP.promote_pattern(
                    str(payload.get("learner", "Mia"))[:40], concept))
            elif self.path == "/api/cohort":
                # Live, deterministic 12-learner simulation in a temp
                # datapack; never touches the demo memory above.
                import benchmark
                self._json(benchmark.run())
            elif self.path == "/api/artifact":
                where = APP.memory.put_artifact(
                    "studytrace-report.md", APP.report_markdown())
                self._json({"stored": where})
            elif self.path == "/api/reset":
                APP.memory.reset()
                APP.traces.clear()
                APP.mastery.clear()
                self._json({"reset": True})
            else:
                self._json({"error": "not found"}, 404)
        except Exception as exc:  # surface backend errors to the demo UI
            self._json({"error": str(exc)}, 502)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8765"))
    print(f"StudyTrace on http://127.0.0.1:{port}  backend={APP.memory.name}")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
