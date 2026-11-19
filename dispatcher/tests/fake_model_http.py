"""Tiny model substitute for the real llama-swap TTL test. No inference or GPU access."""
import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"status":"ok","default_generation_settings":{}}')

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, required=True)
    args = p.parse_args()
    HTTPServer(("127.0.0.1", args.port), Handler).serve_forever()
