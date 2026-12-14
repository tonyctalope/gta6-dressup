import argparse, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import urlparse, parse_qs, quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from settings import APP, DATA
NAME = re.compile(r'^/thumb/(jason|lucia)/([a-z0-9_]+~\d+\.webp)$')
done = {}
lock = threading.Lock()


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(APP), **k)

    def log_message(self, *a):
        pass

    def reply(self, code, body=b'', ctype='text/plain'):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/existing':
            char = parse_qs(u.query)['char'][0]
            d = DATA / char / 'thumbs'
            names = [p.name[:-5] for p in d.glob('*.webp')] if d.exists() else []
            return self.reply(200, json.dumps(names).encode(), 'application/json')
        return super().do_GET()

    def do_POST(self):
        u = urlparse(self.path)
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0))
        m = NAME.match(u.path)
        if m:
            d = DATA / m[1] / 'thumbs'
            d.mkdir(exist_ok=True)
            tmp = d / (m[2] + f'.{threading.get_ident()}.tmp')
            tmp.write_bytes(body)
            os.replace(tmp, d / m[2])
            return self.reply(200)
        if u.path == '/log':
            print(time.strftime('%H:%M:%S'), body.decode(errors='replace'), flush=True)
            return self.reply(200)
        if u.path == '/done':
            q = parse_qs(u.query)
            with lock:
                done[(q['char'][0], int(q['part'][0]))] = body.decode()
            return self.reply(200)
        self.reply(404)


def chromium(url, profile, gpu):
    exe = shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome-stable')
    return subprocess.Popen([
        exe, '--headless=new',
        *(['--use-angle=gl', '--ignore-gpu-blocklist'] if gpu else ['--use-angle=swiftshader', '--enable-unsafe-swiftshader']),
        f'--user-data-dir={profile}', '--no-first-run', '--no-default-browser-check',
        '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
        '--disable-backgrounding-occluded-windows', '--window-size=600,600', url,
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('chars', nargs='*', default=['jason', 'lucia'])
    ap.add_argument('--pages', type=int, default=4)
    ap.add_argument('--cpu', action='store_true', help='software WebGL (when the GPU is busy)')
    ap.add_argument('--limit', type=int, default=0, help='first N items per page (tests)')
    ap.add_argument('--only', default='', help='only the items whose id matches this regular expression')
    a = ap.parse_args()
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(prefix='thumbs-') as tmp:
        for char in a.chars:
            procs = [chromium(f'http://127.0.0.1:{port}/thumbs.html?char={char}&part={i}&parts={a.pages}&limit={a.limit}&only={quote(a.only)}',
                              f'{tmp}/{char}{i}', not a.cpu) for i in range(a.pages)]
            while True:
                with lock:
                    finished = [i for i in range(a.pages) if (char, i) in done]
                for i, p in enumerate(procs):
                    if i not in finished and p.poll() is not None:
                        print(time.strftime('%H:%M:%S'), f'[{char} {i}] chromium exited {p.returncode}', flush=True)
                        done[(char, i)] = 'exited'
                if len(finished) >= a.pages:
                    break
                time.sleep(2)
            for p in procs:
                p.terminate()
            for p in procs:
                try:
                    p.wait(10)
                except subprocess.TimeoutExpired:
                    p.kill()
            n = len(list((DATA / char / 'thumbs').glob('*.webp')))
            print(time.strftime('%H:%M:%S'), f'{char}: {n} images', flush=True)
    srv.shutdown()


if __name__ == '__main__':
    main()
