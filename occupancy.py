import os
import csv
from datetime import datetime, timedelta

# ========================
# SETUP
# ========================

log_folder = "logs"
occupancy_log = os.path.join(log_folder, "occupancy_log.csv")

os.makedirs(log_folder, exist_ok=True)

# Create log file with headers if not exist
if not os.path.exists(occupancy_log):
    with open(occupancy_log, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["Action", "Name", "Timestamp", "Duration(min)"])

# Track currently inside
current_inside = {}
EXIT_TIMEOUT = 20  # seconds out-of-frame allowed before marking exit


# ========================
# UPDATE OCCUPANCY SYSTEM
# ========================

def update_occupancy(detected_names):
    """
    Handles entry/exit logic based on model detections.
    detected_names: list of detected persons in the CURRENT frame
    """

    now = datetime.now()

    # Convert list to set for faster lookup
    detected_set = set(detected_names)

    # --------------------------
    # Handle ENTRY detection
    # --------------------------
    for person in detected_set:
        if person not in current_inside:
            # New entry
            current_inside[person] = {
                "entry_time": now,
                "last_seen": now
            }

            # Print to console
            print(f"[ENTRY] {person} (Current inside: {len(current_inside)})")

            # Log CSV entry
            with open(occupancy_log, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Entry",
                    person,
                    now.strftime("%Y-%m-%d %H:%M:%S"),
                    "-"  # no duration for entry
                ])

        else:
            # Update last seen if already inside
            current_inside[person]["last_seen"] = now

    # --------------------------
    # Handle EXIT detection
    # --------------------------
    to_remove = []
    for person, info in current_inside.items():
        last_seen = info["last_seen"]

        if (now - last_seen).total_seconds() > EXIT_TIMEOUT:
            # Person is considered to have exited
            entry_time = info["entry_time"]
            duration_minutes = round((last_seen - entry_time).total_seconds() / 60, 2)

            # Print exit info
            print(f"[EXIT] {person} (Stayed: {duration_minutes} min | "
                  f"Current inside: {len(current_inside)-1})")

            # Log CSV exit
            with open(occupancy_log, "a", newline="") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "Exit",
                    person,
                    last_seen.strftime("%Y-%m-%d %H:%M:%S"),
                    duration_minutes
                ])

            to_remove.append(person)

    # Remove exited users
    for person in to_remove:
        del current_inside[person]
