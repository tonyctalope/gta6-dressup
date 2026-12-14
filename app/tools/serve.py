"""Local server for the app: python3 -m http.server, but every answer says
"Cache-Control: no-cache", so the browser checks each file again (a cheap 304
when nothing changed) instead of running an old copy of a script after an edit.

    python3 tools/serve.py [port]   (from app/; serve.sh starts it)
"""
import functools
import http.server
import sys


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def log_message(self, *args):
        pass


port = int(sys.argv[1]) if len(sys.argv) > 1 else 8766
handler = functools.partial(Handler, directory='.')
with http.server.ThreadingHTTPServer(('127.0.0.1', port), handler) as httpd:
    httpd.serve_forever()
