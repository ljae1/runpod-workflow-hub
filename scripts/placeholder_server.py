#!/usr/bin/env python3
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

parser = argparse.ArgumentParser()
parser.add_argument("--port", type=int, required=True)
parser.add_argument("--name", default="Service")
args = parser.parse_args()

HTML = f"""<!doctype html><html><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>{args.name}</title><style>body{{margin:0;background:#080b11;color:#f5f7fb;font-family:system-ui,-apple-system,Segoe UI,sans-serif;display:grid;place-items:center;min-height:100vh}}.box{{text-align:center}}h1{{font-size:30px;margin:0 0 8px}}p{{color:#8590a6;margin:0}}.dot{{width:9px;height:9px;border-radius:99px;background:#5276ff;display:inline-block;margin-right:8px;box-shadow:0 0 18px #5276ff}}</style></head><body><div class='box'><h1>{args.name}</h1><p><span class='dot'></span>Starting</p></div></body></html>""".encode()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(HTML)))
        self.end_headers()
        self.wfile.write(HTML)
    def log_message(self, *args):
        return

ThreadingHTTPServer(("0.0.0.0", args.port), Handler).serve_forever()
