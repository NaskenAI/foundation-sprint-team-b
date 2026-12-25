"""Minimal application entry point.

Serves a single ``/health`` endpoint so the app container has something to
run and Docker Compose can health-check it. Business logic belongs to later
milestones.
"""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/health":
            body = b'{"status": "ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_error(404)


def main() -> None:
    port = int(os.environ.get("APP_PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), HealthHandler)
    print(f"foundation_sprint listening on port {port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
