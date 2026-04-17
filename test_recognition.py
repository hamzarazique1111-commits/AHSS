import cv2
import os
from deepface import DeepFace
from datetime import datetime
import csv
from tkinter import Tk
from tkinter.filedialog import askopenfilename

# === Paths ===
authorized_dir = "recognition_dataset/authorized"
test_image_dir = "test_images"
output_dir = "output_tests"
log_folder = "logs"
log_file = os.path.join(log_folder, "test_recognition_log.csv")

# Create folders if missing
for folder in [test_image_dir, output_dir, log_folder]:
    if not os.path.exists(folder):
        os.makedirs(folder)

# Create log file if missing
if not os.path.exists(log_file):
    with open(log_file, mode="w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["Name", "Status", "Confidence", "Date", "Time"])

# === Choose image ===
Tk().withdraw()
print("🖼️ Please choose a test image...")
test_image_path = askopenfilename(initialdir=test_image_dir, title="Select Test Image", filetypes=[("Image Files", "*.jpg *.jpeg *.png")])

if not test_image_path:
    print("⚠️ No image selected. Exiting.")
    exit()

print(f"✅ Image selected: {os.path.basename(test_image_path)}")

# === Load image ===
img = cv2.imread(test_image_path)
if img is None:
    print("⚠️ Could not load the image.")
    exit()

# === Detect faces ===
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
faces = face_cascade.detectMultiScale(gray, 1.3, 5)

if len(faces) == 0:
    print("😶 No faces detected.")
    exit()

# === Process each face ===
for (x, y, w, h) in faces:
    face_img = img[y:y+h, x:x+w]
    try:
        results = DeepFace.find(
            img_path=face_img,
            db_path=authorized_dir,
            enforce_detection=False,
            detector_backend='opencv'
        )

        if len(results[0]) > 0:
            # Closest match
            match_row = results[0].iloc[0]
            name = os.path.basename(os.path.dirname(match_row['identity']))
            distance = match_row['distance']
            confidence = max(0, 100 - distance * 100)

            if distance < 0.45:
                status = "Authorized"
                color = (0, 255, 0)
                label = f"{name} ({confidence:.1f}%)"
            else:
                status = "Unauthorized"
                color = (0, 0, 255)
                label = "Unauthorized"

        else:
            name = "Unknown"
            status = "Unauthorized"
            confidence = 0
            color = (0, 0, 255)
            label = "Unauthorized"

        # === Draw box and label ===
        cv2.rectangle(img, (x, y), (x+w, y+h), color, 2)
        cv2.putText(img, label, (x, y - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

        # === Log to CSV ===
        now = datetime.now()
        with open(log_file, mode="a", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([
                name,
                status,
                f"{confidence:.2f}",
                now.strftime("%Y-%m-%d"),
                now.strftime("%H:%M:%S")
            ])

        print(f"{status}: {name} ({confidence:.2f}%)")

    except Exception as e:
        print(f"⚠️ Error processing face: {e}")

# === Save output ===
output_path = os.path.join(output_dir, f"output_{os.path.basename(test_image_path)}")
cv2.imwrite(output_path, img)
print(f"\n💾 Result saved as: {output_path}")

# === Show output ===
cv2.imshow("Recognition Result", img)
cv2.waitKey(0)
cv2.destroyAllWindows()
