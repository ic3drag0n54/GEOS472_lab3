"""Serve the map locally: uv run python scripts/serve.py  ->  http://localhost:8000

web/index.html is a complete page (D40), so any static web host can serve the web/ folder as is.
This server only adds a wrapper if index.html is ever a bare fragment again.
"""
import http.server, functools, webbrowser
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "web"
HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        '<style>:root{color-scheme:light;padding-top:env(safe-area-inset-top);padding-bottom:env(safe-area-inset-bottom)}'
        'body{margin:0;font:14px system-ui,sans-serif}img{max-width:100%}[hidden]{display:none!important}</style>'
        '</head><body>')

class Handler(http.server.SimpleHTTPRequestHandler):
    def do_GET(self):
        if self.path in ("/", "/index.html"):
            page = (WEB / "index.html").read_text()
            if not page.lstrip().lower().startswith("<!doctype"):   # old fragment form: add the wrapper
                page = HEAD + page + "</body></html>"
            body = page.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers(); self.wfile.write(body)
        else:
            super().do_GET()

if __name__ == "__main__":
    port = 8000
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), functools.partial(Handler, directory=str(WEB)))
    print(f"Serving on http://localhost:{port}  (Ctrl+C to stop)")
    import sys
    if "--no-open" not in sys.argv:
      try: webbrowser.open(f"http://localhost:{port}")
      except Exception: pass
    srv.serve_forever()
