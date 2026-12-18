"""Standalone unprivileged Python Code Lab sandbox runner service.

Deploy as a separate container/service with no database credentials, no API secrets,
read-only root filesystem where possible, and restricted egress.
"""

import hmac
import json
import os
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from app.apexpilot.sandbox_worker import SANDBOX_WORKER as _SANDBOX_WORKER

MAX_CONCURRENT = int(os.environ.get("SANDBOX_MAX_CONCURRENT", "4"))
RUNNER_SECRET = os.environ.get("SANDBOX_RUNNER_SECRET", "")
ENVIRONMENT = os.environ.get("ENVIRONMENT", "production").lower().strip()
_SEM = threading.BoundedSemaphore(MAX_CONCURRENT)


class SandboxHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _send_json(self, status: int, data: dict):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "service": "code-lab-sandbox"})
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self):
        if self.path != "/execute":
            self._send_json(404, {"error": "Not found"})
            return
        if not RUNNER_SECRET and ENVIRONMENT not in {"development", "dev", "local", "test"}:
            self._send_json(503, {"ok": False, "error": "SANDBOX_RUNNER_SECRET is not configured."})
            return
        if RUNNER_SECRET:
            provided = self.headers.get("X-Sandbox-Secret", "")
            if not hmac.compare_digest(provided, RUNNER_SECRET):
                self._send_json(403, {"ok": False, "error": "Unauthorized sandbox caller"})
                return
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0 or length > 512_000:
            self._send_json(400, {"ok": False, "error": "Invalid payload size"})
            return

        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        if not _SEM.acquire(timeout=2.0):
            self._send_json(429, {"ok": False, "error": "Sandbox runner busy; retry shortly."})
            return
        try:
            with tempfile.TemporaryDirectory(prefix="apexpaper_sb_") as tmpdir:
                proc = subprocess.run(
                    [sys.executable, "-I", "-c", _SANDBOX_WORKER],
                    input=raw,
                    capture_output=True,
                    text=True,
                    timeout=8.0,
                    cwd=tmpdir,
                    env={"PATH": os.environ.get("PATH", "")},
                )
            if proc.returncode != 0 and not proc.stdout.strip():
                self._send_json(200, {"ok": False, "error": (proc.stderr or "Sandbox exited abnormally")[:400], "line": 1, "logs": []})
                return
            self._send_json(200, json.loads(proc.stdout.strip().splitlines()[-1]))
        except subprocess.TimeoutExpired:
            self._send_json(200, {"ok": False, "error": "Sandbox execution timed out.", "line": 1, "logs": []})
        except Exception as exc:
            self._send_json(500, {"ok": False, "error": f"Sandbox runner error: {exc}", "line": 1, "logs": []})
        finally:
            _SEM.release()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8090"))
    ThreadingHTTPServer(("0.0.0.0", port), SandboxHandler).serve_forever()
