import os
import cv2
import random
import sqlite3
import threading
from main import run_detection
from datetime import datetime
from flask import (
    Flask, render_template, Response, request, redirect,
    url_for, session, flash, jsonify, g, send_from_directory
)
from werkzeug.security import generate_password_hash, check_password_hash

# ---------------------------------------
#  CONFIG
# ---------------------------------------
app = Flask(__name__)
app.secret_key = "CHANGE_ME_RANDOM"

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(BASE_DIR, "logs")
UNAUTH_DIR = os.path.join(BASE_DIR, "unauthorized_captures")

os.makedirs(LOG_DIR, exist_ok=True)
os.makedirs(UNAUTH_DIR, exist_ok=True)

DETECTION_LOG = os.path.join(LOG_DIR, "detection_log.csv")
OCCUPANCY_LOG = os.path.join(LOG_DIR, "occupancy_log.csv")

# Thread handle and stop event for in-process detection
detection_thread = None
detection_stop_event = None

# ---------------------------------------
#  CAMERA (re-open each frame for stability)
# ---------------------------------------
def get_camera():
    return cv2.VideoCapture(0, cv2.CAP_DSHOW)

# ---------------------------------------
#  DATABASE (LOGIN SYSTEM)
# ---------------------------------------
def get_db():
    db = getattr(g, "_db", None)
    if db is None:
        db = g._db = sqlite3.connect(os.path.join(BASE_DIR, "users.db"))
        db.row_factory = sqlite3.Row
    return db


def init_db():
    conn = sqlite3.connect(os.path.join(BASE_DIR, "users.db"))
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            password_hash TEXT
        )
    """)
    conn.commit()
    conn.close()


init_db()


def create_user(username, password):
    pw_hash = generate_password_hash(password)
    try:
        db = get_db()
        db.execute("INSERT INTO users(username, password_hash) VALUES(?,?)", (username, pw_hash))
        db.commit()
        return True
    except:
        return False


def validate_user(username, password):
    db = get_db()
    row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if row and check_password_hash(row["password_hash"], password):
        return True
    return False


# ---------------------------------------
#  FAKE DETECTION / RECOGNITION ENGINE
# ---------------------------------------
def simulate_detection():
    """
    RANDOMLY RETURNS:
    - "Authorized", name
    - "Unauthorized", None
    """

    authorized_users = ["Samee", "Hamza"]
    is_authorized = random.choice([True, False, False])  # 33% authorized

    if is_authorized:
        return "Authorized", random.choice(authorized_users)
    else:
        return "Unauthorized", None


def log_event(event_type, name=None):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # detection_log.csv
    with open(DETECTION_LOG, "a") as f:
        if name:
            f.write(f"{ts}, {event_type}, {name}\n")
        else:
            f.write(f"{ts}, {event_type}, Unknown\n")

    # occupancy_log.csv
    if event_type == "Authorized":
        with open(OCCUPANCY_LOG, "a") as f:
            f.write(f"{ts}, Enter, {name}\n")


# ---------------------------------------
#  MJPEG STREAM (STABLE CAMERA STREAM)
# ---------------------------------------
def generate_frames():
    cam = get_camera()
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")

    while True:
        success, frame = cam.read()
        if not success:
            continue

        # Run face/person detection on each frame for live overlay
        try:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(30, 30))

            # Draw rectangles and count
            for (i, (x, y, w, h)) in enumerate(faces, start=1):
                cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 255), 2)
                cv2.putText(frame, f"Person {i}", (x, y - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,200,255), 1)

            # Overlay total count
            count_text = f"People: {len(faces)}"
            # background box
            (tw, th), _ = cv2.getTextSize(count_text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)
            cv2.rectangle(frame, (10, 10), (20 + tw, 24 + th), (0,0,0), -1)
            cv2.putText(frame, count_text, (12, 22 + 0), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255,255,255), 2)
        except Exception:
            # If detection fails, just continue and stream original frame
            pass

        ret, buffer = cv2.imencode('.jpg', frame)
        frame = buffer.tobytes()

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')


# ---------------------------------------
#  API ROUTES
# ---------------------------------------

# Dashboard statistics
@app.route("/api/dashboard_stats")
def api_dashboard_stats():
    occupancy = 0
    unauthorized = 0

    if os.path.exists(OCCUPANCY_LOG):
        with open(OCCUPANCY_LOG) as f:
            occupancy = len(f.readlines())

    if os.path.exists(DETECTION_LOG):
        with open(DETECTION_LOG) as f:
            unauthorized = sum("Unauthorized" in line for line in f)

    return jsonify({
        "occupancy": occupancy,
        "unauthorized": unauthorized
    })


# Logs API (fixed for malformed lines)
@app.route("/api/logs")
def api_logs():
    items = []

    if os.path.exists(DETECTION_LOG):
        with open(DETECTION_LOG) as f:
            for line in f:
                line = line.strip()

                if not line:
                    continue

                parts = [p.strip() for p in line.split(",")]

                if len(parts) < 3:
                    continue

                t, event, details = parts[0], parts[1], parts[2]

                items.append({
                    "time": t,
                    "event": event,
                    "details": details
                })

    return jsonify(items)


# Unauthorized image list
@app.route("/api/unauthorized")
def api_unauthorized():
    files = [f.strip() for f in os.listdir(UNAUTH_DIR)]
    files.sort(reverse=True)
    return jsonify(files)


# Serve unauthorized images
@app.route("/unauth_img/<path:filename>")
def unauth_img(filename):
    return send_from_directory(UNAUTH_DIR, filename)


# ---------------------------------------
#  PAGE ROUTES
# ---------------------------------------

@app.route("/")
def home():
    if "user" in session:
        return redirect("/dashboard")
    return redirect("/login")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = request.form["username"]
        pw = request.form["password"]
        if validate_user(user, pw):
            session["user"] = user
            return redirect("/dashboard")
        flash("Invalid login!", "danger")

    return render_template("login.html")


@app.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        user = request.form["username"]
        pw = request.form["password"]
        confirm = request.form["confirm"]

        if pw != confirm:
            flash("Passwords do not match", "danger")
        elif create_user(user, pw):
            flash("Account created, login now", "success")
            return redirect("/login")
        else:
            flash("Username already exists", "danger")

    return render_template("signup.html")


@app.route("/logout")
def logout():
    session.pop("user", None)
    flash("You have been logged out.", "info")
    return redirect("/login")


def login_required(f):
    def wrapper(*args, **kwargs):
        if "user" not in session:
            return redirect("/login")
        return f(*args, **kwargs)
    wrapper.__name__ = f.__name__
    return wrapper


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", user=session["user"], active="dashboard")


@app.route("/live")
@login_required
def live():
    return render_template("live.html", user=session["user"], active="live")


@app.route("/logs")
@login_required
def logs_page():
    return render_template("logs.html", user=session["user"], active="logs")


@app.route("/unauthorized")
@login_required
def unauthorized_page():
    return render_template("unauthorized.html", user=session["user"], active="unauthorized")


# Video stream route
@app.route("/video_feed")
def video_feed():
    return Response(generate_frames(), mimetype="multipart/x-mixed-replace; boundary=frame")


@app.route("/start_detection", methods=["POST"])
@login_required
def start_detection():
    """Start the detection loop in a background thread using `run_detection`."""
    global detection_thread, detection_stop_event
    if detection_thread and detection_thread.is_alive():
        return jsonify({"started": False, "message": "Detection already running"}), 409

    detection_stop_event = threading.Event()
    detection_thread = threading.Thread(target=run_detection, args=(detection_stop_event,), daemon=True)
    detection_thread.start()
    return jsonify({"started": True})


@app.route("/stop_detection", methods=["POST"])
@login_required
def stop_detection():
    """Stop the background detection thread if running."""
    global detection_thread, detection_stop_event
    if not detection_thread or not detection_thread.is_alive():
        return jsonify({"stopped": False, "message": "No detection process running"}), 409

    try:
        detection_stop_event.set()
        detection_thread.join(timeout=5)
    except Exception:
        pass
    finally:
        detection_thread = None
        detection_stop_event = None

    return jsonify({"stopped": True})


@app.route("/detection_status")
@login_required
def detection_status():
    """Return whether the detection thread is currently running."""
    running = detection_thread is not None and detection_thread.is_alive()
    return jsonify({"running": running})


# Local-only variants: allow control from localhost without login (safer for local testing)
def _is_local_request():
    addr = request.remote_addr
    return addr in ("127.0.0.1", "::1")


@app.route("/_local_start_detection", methods=["POST"])
def local_start_detection():
    if not _is_local_request():
        return jsonify({"started": False, "message": "Forbidden"}), 403
    return start_detection()


@app.route("/_local_stop_detection", methods=["POST"])
def local_stop_detection():
    if not _is_local_request():
        return jsonify({"stopped": False, "message": "Forbidden"}), 403
    return stop_detection()


@app.route("/_local_detection_status")
def local_detection_status():
    if not _is_local_request():
        return jsonify({"running": False}), 403
    return detection_status()


# ---------------------------------------
# RUN SERVER
# ---------------------------------------
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
