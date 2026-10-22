"""Isolated Render PostgreSQL connectivity smoke test; never touches VIDA production."""
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer

def check():
    dsn = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not dsn:
        return "not_configured"
    try:
        import psycopg
        with psycopg.connect(dsn, connect_timeout=5, options="-c default_transaction_read_only=on") as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1, current_setting('server_version')")
                row = cur.fetchone()
                if row and row[0] == 1:
                    return "connected"
    except Exception:
        return "connection_failed"
    return "unexpected_response"

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/health":
            self.send_error(404)
            return
        result = check()
        payload = json.dumps({"status": result}).encode()
        self.send_response(200 if result == "connected" else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), Handler).serve_forever()
