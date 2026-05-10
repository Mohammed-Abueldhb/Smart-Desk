"""
Smart Desk — Data Server  (no external packages needed)
Run:  python server.py
Then open:  http://localhost:8000/dashboard
"""
import os, sys, time, subprocess, threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path

PORT     = 8000
BASE_DIR = Path(__file__).parent
CSV_FILE = BASE_DIR / "session_log.csv"
DETECTOR = BASE_DIR / "smart_desk_detector_fixed.py"

MIME = {
    '.html': 'text/html',
    '.css':  'text/css',
    '.js':   'application/javascript',
    '.csv':  'text/csv',
}

detector_proc = None

# ── Start detector ───────────────────────────────────────────────────────────
def start_detector():
    global detector_proc
    if not DETECTOR.exists():
        print(f"  [WARN] {DETECTOR.name} not found — start it manually")
        return
    print(f"  Launching {DETECTOR.name} ...")
    detector_proc = subprocess.Popen(
        [sys.executable, str(DETECTOR)],
        cwd=str(BASE_DIR),
    )
    print(f"  Detector PID: {detector_proc.pid}")

# ── HTTP handler ─────────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass  # silence request log

    def _send(self, code, ctype, body: bytes, extra_headers=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache, no-store')
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()

    def do_GET(self):
        path = self.path.split('?')[0].rstrip('/')

        # ── /api/session  →  send CSV ──
        if path == '/api/session':
            for _ in range(6):
                try:
                    body = CSV_FILE.read_bytes()
                    self._send(200, 'text/csv; charset=utf-8', body)
                    return
                except FileNotFoundError:
                    self._send(404, 'text/plain',
                               b'session_log.csv not ready yet')
                    return
                except PermissionError:
                    time.sleep(0.05)   # file briefly locked by detector
            self._send(503, 'text/plain', b'File locked, retry')
            return

        # ── /dashboard  →  smart_desk_dashboard.html ──
        if path in ('', '/dashboard', '/dashboard.html'):
            self._serve_file(BASE_DIR / 'smart_desk_dashboard.html')
            return

        # ── /  →  index.html ──
        if path in ('/', '/index.html', '/index'):
            self._serve_file(BASE_DIR / 'index.html')
            return

        # ── static assets (index.css, index.js, etc.) ──
        target = BASE_DIR / path.lstrip('/')
        if target.exists() and target.suffix in MIME:
            self._serve_file(target)
            return

        self._send(404, 'text/plain', b'Not found')

    def _serve_file(self, path: Path):
        if not path.exists():
            self._send(404, 'text/plain',
                       f'{path.name} not found'.encode())
            return
        ctype = MIME.get(path.suffix, 'application/octet-stream')
        self._send(200, ctype + '; charset=utf-8', path.read_bytes())

# ── Main ─────────────────────────────────────────────────────────────────────
if __name__ == '__main__':
    print('\n  ┌─────────────────────────────────┐')
    print('  │   Smart Desk  —  Data Server    │')
    print('  └─────────────────────────────────┘')

    t = threading.Thread(target=start_detector, daemon=True)
    t.start()
    t.join(timeout=1)   # wait up to 1 s for detector to start

    print(f'\n  Dashboard  →  http://localhost:{PORT}/dashboard')
    print('  Home page  →  http://localhost:{PORT}')
    print('  Press Ctrl+C to stop.\n')

    try:
        HTTPServer(('localhost', PORT), Handler).serve_forever()
    except KeyboardInterrupt:
        print('\n  Stopping ...')
        if detector_proc and detector_proc.poll() is None:
            detector_proc.terminate()
            print('  Detector stopped.')
