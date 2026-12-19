"""Run the local review app: python app.py"""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs, urlsplit

from reviewlab.metrics import Benchmark, ROOT
from reviewlab.store import Reviews, StaleVersion

ASSETS = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript"), "/favicon.svg": ("favicon.svg", "image/svg+xml")}


class Handler(BaseHTTPRequestHandler):
    server_version = "ReviewLab/1"

    def reply(self, data, status=200, content_type="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                         "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(body)

    def allowed(self):
        hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        host = self.headers.get("Host")
        origin = self.headers.get("Origin")
        if host not in hosts or (origin is not None and origin != "http://" + host):
            self.reply({"error": "Local requests only"}, 403)
            return False
        return True

    def do_GET(self):
        if not self.allowed():
            return
        path = urlsplit(self.path)
        if path.path in ASSETS:
            name, kind = ASSETS[path.path]
            return self.reply((ROOT / "web" / name).read_bytes(), content_type=kind)
        if path.path == "/api/info":
            return self.reply(self.server.dataset.info)
        if path.path == "/api/compare":
            try:
                q = parse_qs(path.query, max_num_fields=2, strict_parsing=True)
                return self.reply(self.server.dataset.compare(q["base"][0], q["candidate"][0]))
            except (KeyError, ValueError):
                return self.reply({"error": "Choose two distinct models"}, 400)
        if path.path == "/api/reviews":
            return self.reply(self.server.reviews.all())
        return self.reply({"error": "Unknown resource"}, 404)

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/api/reviews":
            return self.reply({"error": "Unknown resource"}, 404)
        if self.headers.get_content_type() != "application/json":
            return self.reply({"error": "JSON required"}, 415)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 4096:
                return self.reply({"error": "Invalid request size"}, 413)
            payload = json.loads(self.rfile.read(size).decode("utf-8"))
            return self.reply(self.server.reviews.save(payload))
        except StaleVersion:
            return self.reply({"error": "Review was modified in another tab"}, 409)
        except (ValueError, RecursionError):
            return self.reply({"error": "Invalid review"}, 400)
        except sqlite3.OperationalError:
            return self.reply({"error": "Cannot write review. Please retry."}, 503)


def make_server(port=8765, db=ROOT / ".local" / "reviews.sqlite"):
    dataset = Benchmark()
    reviews = Reviews(db, dataset)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.dataset, server.reviews = dataset, reviews
    return server


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--db", type=Path, default=ROOT / ".local" / "reviews.sqlite")
    options = ap.parse_args()
    with make_server(options.port, options.db) as httpd:
        print(f"ReviewLab: http://127.0.0.1:{httpd.server_port}/    Ctrl+C to stop", flush=True)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
