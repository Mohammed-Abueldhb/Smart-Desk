"""
Smart Desk Monitor v6 — FULLY FIXED
- Absent when stand up from laptop
- Phone alert when phone detected  
- Drowsy alert when eyes closed
- Distracted when head turned

Usage:
    python smart_desk_detector.py --port COM4
    python smart_desk_detector.py --port COM4 --test
"""

import cv2, serial, time, csv, argparse, os, math, urllib.request, numpy as np, threading, json
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path as _Path
from datetime import datetime
from ultralytics import YOLO
import mediapipe as mp
from mediapipe.tasks.python.vision.face_landmarker import FaceLandmarker, FaceLandmarkerOptions
from mediapipe.tasks.python.core.base_options import BaseOptions
from mediapipe.tasks.python.vision.core.vision_task_running_mode import VisionTaskRunningMode

# ══════════════════════════════════════════════════════════════════
#  SETTINGS — 
# ══════════════════════════════════════════════════════════════════
CAMERA_INDEX        = 0
SERIAL_PORT         = "COM3"
SERIAL_BAUD         = 9600

HEAD_TURN_SECONDS   = 5
EYES_CLOSED_SECONDS = 2
ABSENT_SECONDS      = 3

EAR_THRESHOLD       = 0.22    
HEAD_YAW_THRESHOLD  = 30      

YOLO_INTERVAL       = 0.8     
CONFIDENCE          = 0.35

# ══════════════════════════════════════════════════════════════════
#  STATES & COMMANDS
# ══════════════════════════════════════════════════════════════════
S_STUDYING   = "studying"
S_DISTRACTED = "distracted"
S_PHONE      = "phone"
S_ABSENT     = "absent"
S_DROWSY     = "drowsy"

# Single byte per state — must match Arduino switch()
CMD = {
    S_STUDYING:   b'S',
    S_DISTRACTED: b'D',
    S_PHONE:      b'P',
    S_ABSENT:     b'A',
    S_DROWSY:     b'Z',
}

LEFT_EYE  = [362, 385, 387, 263, 373, 380]
RIGHT_EYE = [33,  160, 158, 133, 153, 144]

# ══════════════════════════════════════════════════════════════════
#  MEDIAPIPE SETUP
# ══════════════════════════════════════════════════════════════════
MODEL_FILE = 'face_landmarker.task'

def download_model():
    if not os.path.exists(MODEL_FILE):
        url = 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task'
        print('[INFO] Downloading MediaPipe model (~30MB)...')
        urllib.request.urlretrieve(url, MODEL_FILE)
        print('[INFO] Done.')

download_model()

face_landmarker = FaceLandmarker.create_from_options(FaceLandmarkerOptions(
    base_options=BaseOptions(model_asset_path=MODEL_FILE),
    running_mode=VisionTaskRunningMode.IMAGE,
    num_faces=1,
    min_face_detection_confidence=0.5,
    min_face_presence_confidence=0.5,
    min_tracking_confidence=0.5,
))

# ══════════════════════════════════════════════════════════════════
#  MATH HELPERS
# ══════════════════════════════════════════════════════════════════
def dist(a, b):
    return math.hypot(a[0]-b[0], a[1]-b[1])

def ear(lm, indices, W, H):
    try:
        p = [(int(lm[i].x*W), int(lm[i].y*H)) for i in indices]
        return (dist(p[1],p[5]) + dist(p[2],p[4])) / (2.0 * dist(p[0],p[3]) + 1e-6)
    except:
        return 0.3   # safe default = eyes open

def yaw_angle(lm, W, H):
    try:
        le  = (lm[263].x*W, lm[263].y*H)
        re  = (lm[33].x*W,  lm[33].y*H)
        nos = (lm[1].x*W,   lm[1].y*H)
        mid = ((le[0]+re[0])/2, (le[1]+re[1])/2)
        fw  = dist(le, re)
        return math.degrees(math.asin(max(-1, min(1, (mid[0]-nos[0]) / (fw+1e-6)))))
    except:
        return 0.0

# ══════════════════════════════════════════════════════════════════
#  ARDUINO SERIAL
# ══════════════════════════════════════════════════════════════════
class Arduino:
    def __init__(self, port):
        self.port        = port
        self.ser         = None
        self.last_sent   = None
        self._connect()

    def _connect(self):
        try:
            self.ser = serial.Serial(self.port, SERIAL_BAUD, timeout=1)
            print(f"[Arduino] Connecting to {self.port}...")
            time.sleep(2.5)                      # wait for Arduino reset
            self.ser.reset_input_buffer()
            print(f"[Arduino] Ready ✓")
        except Exception as e:
            print(f"[Arduino] Not found: {e}")
            self.ser = None

    def send(self, state):
        """Send state — always sends even if same state (reliable)"""
        cmd = CMD.get(state, b'S')
        if not self.ser:
            self._connect()
            if not self.ser:
                return
        try:
            self.ser.write(cmd)
            self.ser.flush()
            self.last_sent = state
            print(f"[Arduino →] {cmd.decode()} ({state})")
        except Exception as e:
            print(f"[Arduino] Send error: {e}")
            self.ser         = None
            self.last_sent   = None

    def send_if_changed(self, state):
        """Send only when state changes"""
        if state != self.last_sent:
            self.send(state)

    def close(self):
        if self.ser:
            try:
                self.ser.write(b'S')
                self.ser.flush()
                time.sleep(0.1)
                self.ser.close()
            except:
                pass

# ══════════════════════════════════════════════════════════════════
#  STATE MACHINE  ← الجزء المُصلح بالكامل
# ══════════════════════════════════════════════════════════════════
class DeskMonitor:
    def __init__(self):
        self.state          = S_STUDYING
        self.state_since    = time.time()

        # timers
        self.face_last_seen  = time.time()
        self.head_turn_since = None         
        self.eyes_closed_since = None        
        self.closed_frames   = 0

        # for overlay
        self.ear_val  = 0.3
        self.yaw_val  = 0.0
        self.debug    = {}

    # ── الدالة الأساسية ──────────────────────────────────────────
    def decide(self, face_res, phone_det, W, H):
        """
        Returns the state that SHOULD be active RIGHT NOW.
        No buffering here — buffering is done in the main loop.
        """
        now = time.time()

        # ① Phone detected → highest priority
        if phone_det:
            self._clear_timers()
            return S_PHONE

        # ② No face detected
        if not face_res or not face_res.face_landmarks:
            if now - self.face_last_seen >= ABSENT_SECONDS:
                self._clear_timers()
                return S_ABSENT
            return self.state   # keep current briefly

        # ── Face found ──────────────────────────────────────────
        self.face_last_seen = now
        lm = face_res.face_landmarks[0]

        avg_ear = (ear(lm, LEFT_EYE,  W, H) +
                   ear(lm, RIGHT_EYE, W, H)) / 2.0
        yaw     = yaw_angle(lm, W, H)

        self.ear_val = avg_ear
        self.yaw_val = yaw
        self.debug   = {"ear": round(avg_ear,3), "yaw": round(yaw,1)}

        # ③ Eyes closed → drowsy
        if avg_ear < EAR_THRESHOLD:
            self.closed_frames += 1
            if self.closed_frames >= 3:
                if self.eyes_closed_since is None:
                    self.eyes_closed_since = now
                if now - self.eyes_closed_since >= EYES_CLOSED_SECONDS:
                    return S_DROWSY
            return self.state   # still counting
        else:
            self.closed_frames     = 0
            self.eyes_closed_since = None

        # ④ Head turned → distracted
        if abs(yaw) > HEAD_YAW_THRESHOLD:
            if self.head_turn_since is None:
                self.head_turn_since = now
            if now - self.head_turn_since >= HEAD_TURN_SECONDS:
                return S_DISTRACTED
            return S_STUDYING   # grace period
        else:
            self.head_turn_since = None

        # ⑤ All good → studying
        return S_STUDYING

    def _clear_timers(self):
        self.head_turn_since   = None
        self.eyes_closed_since = None
        self.closed_frames     = 0

    def head_turn_progress(self):
        if self.head_turn_since is None:
            return 0.0
        return min(1.0, (time.time()-self.head_turn_since) / HEAD_TURN_SECONDS)

    def eye_close_progress(self):
        if self.eyes_closed_since is None:
            return 0.0
        return min(1.0, (time.time()-self.eyes_closed_since) / EYES_CLOSED_SECONDS)

    def set_state(self, s):
        self.state       = s
        self.state_since = time.time()

    def state_duration(self):
        return int(time.time() - self.state_since)

# ══════════════════════════════════════════════════════════════════
#  YOLO PHONE DETECTION
# ══════════════════════════════════════════════════════════════════
def detect_phone(model, frame):
    try:
        res = model(frame, verbose=False, classes=[67], conf=CONFIDENCE)
        if res and res[0].boxes is not None:
            for box in res[0].boxes:
                if float(box.conf[0]) >= CONFIDENCE:
                    return True, [int(x) for x in box.xyxy[0].tolist()]
        return False, None
    except:
        return False, None

# ══════════════════════════════════════════════════════════════════
#  OVERLAY DRAWING
# ══════════════════════════════════════════════════════════════════
STATE_COLORS = {
    S_STUDYING:   (50,  200, 80),
    S_DISTRACTED: (0,   200, 255),
    S_PHONE:      (30,  50,  220),
    S_ABSENT:     (160, 160, 160),
    S_DROWSY:     (0,   0,   255),
}
STATE_LABELS = {
    S_STUDYING:   "STUDYING   [Green LED]",
    S_DISTRACTED: "DISTRACTED [Blue LED]",
    S_PHONE:      "PHONE USE  [Red + Beep]",
    S_ABSENT:     "ABSENT     [Blue Blink]",
    S_DROWSY:     "DROWSY     [Red + Alarm]",
}

def draw_bar(frame, y, pct, color, label):
    W = frame.shape[1]
    cv2.rectangle(frame, (10, y),   (W-10, y+14), (40,40,40), -1)
    cv2.rectangle(frame, (10, y),   (10+int((W-20)*pct), y+14), color, -1)
    cv2.putText(frame, label, (12, y+11),
                cv2.FONT_HERSHEY_SIMPLEX, 0.38, (255,255,255), 1)

def draw_overlay(frame, mon, phone_det, phone_box):
    H, W = frame.shape[:2]
    cv2.rectangle(frame, (0,0), (W,160), (0,0,0), -1)

    # State
    col = STATE_COLORS.get(mon.state, (200,200,200))
    cv2.putText(frame, STATE_LABELS.get(mon.state, mon.state),
                (10,30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, col, 2)

    # Duration
    d = mon.state_duration()
    cv2.putText(frame, f"{d//60}m {d%60}s",
                (W-110,30), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255,255,255), 1)

    # EAR & Yaw
    ec = (0,0,255) if mon.ear_val < EAR_THRESHOLD else (0,255,0)
    yc = (0,0,255) if abs(mon.yaw_val) > HEAD_YAW_THRESHOLD else (0,255,0)
    cv2.putText(frame, f"EAR: {mon.ear_val:.3f}  (closed < {EAR_THRESHOLD})",
                (10,55), cv2.FONT_HERSHEY_SIMPLEX, 0.48, ec, 1)
    cv2.putText(frame, f"Yaw: {mon.yaw_val:.1f}deg  (distracted > +/-{HEAD_YAW_THRESHOLD}deg)",
                (10,74), cv2.FONT_HERSHEY_SIMPLEX, 0.48, yc, 1)

    # Progress bars
    hp = mon.head_turn_progress()
    ep = mon.eye_close_progress()
    if hp > 0:
        draw_bar(frame, 82, hp, (0,165,255),
                 f"Head turned: {hp*HEAD_TURN_SECONDS:.0f}s / {HEAD_TURN_SECONDS}s")
    if ep > 0 and mon.state != S_DROWSY:
        draw_bar(frame, 100, ep, (0,0,200),
                 f"Eyes closed: {ep*EYES_CLOSED_SECONDS:.1f}s / {EYES_CLOSED_SECONDS}s")

    # Wake up warning
    if mon.state == S_DROWSY:
        cv2.putText(frame, "!!! WAKE UP !!!",
                    (10,145), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0,0,255), 2)

    # Phone box
    if phone_det and phone_box:
        x1,y1,x2,y2 = phone_box
        cv2.rectangle(frame, (x1,y1), (x2,y2), (0,0,255), 3)
        cv2.putText(frame, "PHONE!", (x1,y1-8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,0,255), 2)

# ══════════════════════════════════════════════════════════════════
#  LOGGING
# ══════════════════════════════════════════════════════════════════
LOG = "session_log.csv"
def init_log():
    if not os.path.exists(LOG):
        with open(LOG,"w",newline="") as f:
            csv.writer(f).writerow(["time","state","dur_sec","ear","yaw"])

def log_state(state, dur, ear_v, yaw_v):
    try:
        with open(LOG,"a",newline="") as f:
            csv.writer(f).writerow([datetime.now().isoformat(),
                                    state, round(dur,1),
                                    round(ear_v,3), round(yaw_v,1)])
    except: pass

# ══════════════════════════════════════════════════════════════════
#  BUILT-IN DASHBOARD SERVER  (background daemon thread — read-only)
#  Serves session_log.csv and the dashboard HTML without any extra script.
#  Open:  http://localhost:8000/dashboard
# ══════════════════════════════════════════════════════════════════
_BASE = _Path(__file__).parent
_MIME = {'.html': 'text/html', '.css': 'text/css', '.js': 'application/javascript'}
_live = {'state': 'studying', 'ear': 0.3, 'yaw': 0.0, 'phone': False}

class _DashHandler(BaseHTTPRequestHandler):
    def log_message(self, *a): pass          # silence access log

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-cache, no-store')

    def do_OPTIONS(self):
        self.send_response(204); self._cors(); self.end_headers()

    def do_GET(self):
        p = self.path.split('?')[0].rstrip('/')

        if p == '/api/current':              # ── live state endpoint ──
            body = json.dumps(_live).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self._cors(); self.end_headers(); self.wfile.write(body)
            return

        if p == '/api/session':              # ── CSV data endpoint ──
            fp = _BASE / LOG
            for _ in range(5):
                try:
                    body = fp.read_bytes()
                    self.send_response(200)
                    self.send_header('Content-Type', 'text/csv; charset=utf-8')
                    self.send_header('Content-Length', str(len(body)))
                    self._cors(); self.end_headers(); self.wfile.write(body)
                    return
                except FileNotFoundError:
                    self.send_response(404); self._cors(); self.end_headers()
                    self.wfile.write(b'Session not started yet'); return
                except PermissionError:
                    time.sleep(0.04)
            self.send_response(503); self._cors(); self.end_headers()
            return

        # ── HTML / static files ──
        if p in ('', '/dashboard', '/dashboard.html'):
            self._serve('smart_desk_dashboard.html')
        elif p in ('/index', '/index.html'):
            self._serve('index.html')
        else:
            self._serve(p.lstrip('/'))

    def _serve(self, name):
        fp = _BASE / name
        if not fp.exists():
            self.send_response(404); self.end_headers()
            self.wfile.write(f'{name} not found'.encode()); return
        mt = _MIME.get(fp.suffix, 'application/octet-stream')
        body = fp.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', mt + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers(); self.wfile.write(body)

def _start_dashboard_server(port=8000):
    def _run():
        try:
            srv = HTTPServer(('localhost', port), _DashHandler)
            srv.serve_forever()
        except OSError as e:
            print(f'[Dashboard] Port {port} busy: {e}')
    threading.Thread(target=_run, daemon=True, name='DashboardServer').start()
    print(f'[Dashboard] http://localhost:{port}/dashboard')

# ══════════════════════════════════════════════════════════════════
#  MAIN
# ══════════════════════════════════════════════════════════════════
def main(port, test_mode):
    global HEAD_TURN_SECONDS, EYES_CLOSED_SECONDS, ABSENT_SECONDS

    if test_mode:
        HEAD_TURN_SECONDS   = 4
        EYES_CLOSED_SECONDS = 2
        ABSENT_SECONDS      = 3
        print("⚡ TEST MODE: fast thresholds")

    print("="*55)
    print("Smart Desk Monitor v6")
    print(f"  Head turn   : {HEAD_TURN_SECONDS}s → DISTRACTED + Blue LED")
    print(f"  Eyes closed : {EYES_CLOSED_SECONDS}s → DROWSY + Red LED + Alarm")
    print(f"  Absent      : {ABSENT_SECONDS}s  → ABSENT + Blue Blink")
    print(f"  Phone       : instant → PHONE + Red LED + Beep")
    print("  Keys: Q=quit  R=reset  T=test LEDs")
    print("="*55)

    # Load YOLO
    print("[INFO] Loading YOLO...")
    try:
        yolo = YOLO("yolov8n.pt")
        yolo.fuse()
    except Exception as e:
        print(f"[ERROR] YOLO: {e}"); return

    # Camera
    cap = cv2.VideoCapture(CAMERA_INDEX)
    if not cap.isOpened():
        print("[ERROR] Camera not found"); return
    cap.set(cv2.CAP_PROP_FRAME_WIDTH,  640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

    # Arduino
    ard = Arduino(port) if port else None

    init_log()
    mon = DeskMonitor()

    # Send initial state
    if ard:
        ard.send(S_STUDYING)

    # ── buffering variables (simple & reliable) ──────────────────
    candidate       = S_STUDYING 
    candidate_since = time.time()
    CONFIRM_TIME    = 0.8         

    last_phone_t = 0
    phone_det    = False
    phone_box    = None

    try:
        while True:
            ret, frame = cap.read()
            if not ret: time.sleep(0.01); continue

            frame = cv2.flip(frame, 1)
            H, W  = frame.shape[:2]

            # MediaPipe
            rgb      = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            face_res = face_landmarker.detect(
                mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))

            # YOLO phone check
            now = time.time()
            if now - last_phone_t >= YOLO_INTERVAL:
                last_phone_t      = now
                phone_det, phone_box = detect_phone(yolo, frame)

            # ── Decide new state ─────────────────────────────────
            wanted = mon.decide(face_res, phone_det, W, H)

            # ── Simple confirm buffer ────────────────────────────
            # Phone & Absent are urgent → apply immediately
            # Others need CONFIRM_TIME seconds of consistency
            if wanted != mon.state:
                if wanted in (S_PHONE, S_ABSENT):
                    # Urgent: apply immediately
                    log_state(mon.state, mon.state_duration(), mon.ear_val, mon.yaw_val)
                    mon.set_state(wanted)
                    if ard: ard.send(wanted)
                    candidate = wanted
                else:
                    if wanted != candidate:
                        candidate       = wanted
                        candidate_since = now
                    elif now - candidate_since >= CONFIRM_TIME:
                        # Confirmed!
                        log_state(mon.state, mon.state_duration(), mon.ear_val, mon.yaw_val)
                        print(f"[STATE] {mon.state} → {wanted}  "
                              f"(EAR:{mon.ear_val:.3f} Yaw:{mon.yaw_val:.1f}deg)")
                        mon.set_state(wanted)
                        if ard: ard.send(wanted)
                        candidate = wanted
            else:
                candidate = wanted   # reset candidate if back to current state

            _live.update({'state': mon.state, 'ear': round(mon.ear_val, 3),
                          'yaw': round(mon.yaw_val, 1), 'phone': phone_det})

            # ── Draw & Show ──────────────────────────────────────
            draw_overlay(frame, mon, phone_det, phone_box)
            cv2.imshow("Smart Desk Monitor v6", frame)

            # ── Keys ─────────────────────────────────────────────
            key = cv2.waitKey(1) & 0xFF

            if key == ord('q'):
                break

            elif key == ord('r'):
                mon._clear_timers()
                candidate = mon.state
                print("[INFO] Timers reset")

            elif key == ord('t'):
                # Test all LEDs and buzzer
                print("[TEST] Cycling: S → D → P → A → Z → S")
                for s in [S_STUDYING, S_DISTRACTED, S_PHONE,
                           S_ABSENT,   S_DROWSY,    S_STUDYING]:
                    print(f"  → {s}")
                    if ard:
                        ard.send(s)
                    time.sleep(3)
                mon.set_state(S_STUDYING)
                candidate = S_STUDYING
                print("[TEST] Done.")

    except KeyboardInterrupt:
        print("\n[INFO] Stopped by user.")
    except Exception as e:
        import traceback
        print(f"[ERROR] {e}")
        traceback.print_exc()
    finally:
        log_state(mon.state, mon.state_duration(), mon.ear_val, mon.yaw_val)
        cap.release()
        cv2.destroyAllWindows()
        face_landmarker.close()
        if ard: ard.close()
        print("[Done] Session ended.")

# ══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port",        default="COM3")
    ap.add_argument("--no-arduino",  action="store_true")
    ap.add_argument("--test",        action="store_true",
                    help="Fast thresholds for hardware testing")
    args = ap.parse_args()
    _start_dashboard_server(port=8000)
    main(None if args.no_arduino else args.port, args.test)