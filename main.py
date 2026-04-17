from deepface import DeepFace
import cv2
import numpy as np
import os
import csv
from datetime import datetime, timedelta
from mail import send_alert_email
from occupancy import update_occupancy  # << UPDATED
import threading


# ========================
# 🔹 PATH SETUP
# ========================
dataset_path = "recognition_dataset/authorized"
log_folder = "logs"
unauth_folder = "unauthorized_captures"
log_file = os.path.join(log_folder, "detection_log.csv")

os.makedirs(log_folder, exist_ok=True)
os.makedirs(unauth_folder, exist_ok=True)

if not os.path.exists(log_file):
    with open(log_file, "w", newline="") as f:
        csv.writer(f).writerow(["Name", "Confidence", "Date", "Time"])


# ========================
# 🔹 CAMERA & SETTINGS
# ========================
def run_detection(stop_event: threading.Event = None):
    """Run the main detection loop. If `stop_event` is provided, the loop will exit when it's set."""
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 480)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 360)
    print("🎥 Smart Security System Running — Press 'q' to quit")

    face_cascade = cv2.CascadeClassifier(
        cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
    )

    frame_count = 0
    recognition_interval = 15
    smooth_faces = {}
    last_identities = []

    # EMAIL COOLDOWN
    last_email_time = datetime.min
    EMAIL_COOLDOWN = timedelta(minutes=1)

    # EXIT DETECTION
    last_seen = {}
    EXIT_TIMEOUT = 20

    def smooth_box(face_id, new_box, alpha=0.4):
        prev = smooth_faces.get(face_id)
        smoothed = [int(prev[i] * (1 - alpha) + new_box[i] * alpha) for i in range(4)] \
            if prev else list(new_box)
        smooth_faces[face_id] = smoothed
        return smoothed

    while True:
        if stop_event and stop_event.is_set():
            break

        ret, frame = cap.read()
        if not ret:
            print("⚠ Failed to grab frame.")
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = face_cascade.detectMultiScale(gray, 1.3, 5)

        detected_names = []

        if frame_count % recognition_interval == 0:
            last_identities.clear()

            for (x, y, w, h) in faces:
                face_img = frame[y:y + h, x:x + w]

                try:
                    result = DeepFace.find(
                        img_path=face_img,
                        db_path=dataset_path,
                        enforce_detection=False,
                        detector_backend="opencv",
                    )

                    if len(result[0]) > 0:
                        identity = result[0]["identity"][0].split("\\")[-2]
                        confidence = 100 - (result[0]["distance"][0] * 100)
                    else:
                        identity, confidence = "Unknown", 0

                    now = datetime.now()
                    with open(log_file, "a", newline="") as f:
                        csv.writer(f).writerow([
                            identity,
                            f"{confidence:.2f}",
                            now.strftime("%Y-%m-%d"),
                            now.strftime("%H:%M:%S")
                        ])

                    if identity == "Unknown":
                        if now - last_email_time > EMAIL_COOLDOWN:
                            last_email_time = now
                            filename = f"unauth_{now.strftime('%Y%m%d_%H%M%S')}.jpg"
                            image_path = os.path.join(unauth_folder, filename)
                            cv2.imwrite(image_path, frame)
                            print(f"🚨 Unauthorized detected → {filename}")

                            send_alert_email(
                                subject="🚨 Unauthorized Access Detected",
                                body=f"An unknown person was detected at {now.strftime('%H:%M:%S')}. Image attached.",
                                image_path=image_path,
                            )
                    else:
                        detected_names.append(identity)
                        last_seen[identity] = datetime.now()

                    last_identities.append((x, y, w, h, identity, confidence))

                except Exception as e:
                    print(f"⚠ Error: {e}")

        update_occupancy(detected_names)

        for (x, y, w, h, identity, confidence) in last_identities:
            face_id = identity if identity != "Unknown" else "unauthorized"
            x, y, w, h = smooth_box(face_id, (x, y, w, h))

            color = (0, 255, 0) if identity != "Unknown" else (0, 0, 255)

            cv2.rectangle(frame, (x, y), (x + w, y + h), color, 2)
            cv2.putText(
                frame,
                f"{identity} ({confidence:.1f}%)",
                (x, y - 10),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                color,
                2,
            )

        cv2.imshow("Smart Security System", frame)
        frame_count += 1

        if cv2.waitKey(10) & 0xFF == ord("q"):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    run_detection()