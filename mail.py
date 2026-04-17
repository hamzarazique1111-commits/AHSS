import smtplib
from email.message import EmailMessage
from datetime import datetime

# ========================
# 🔹 CONFIGURATION
# ========================

SENDER_EMAIL = "Hamzarazique1234@gmail.com"
APP_PASSWORD = "fxcs dobg xtfe baxf"
RECEIVER_EMAIL = "Hamzarazique1234@gmail.com"

# ========================
# 🔹 SEND EMAIL FUNCTION
# ========================
def send_alert_email(subject, body, image_path=None):
    """
    Sends an email alert with optional image attachment.
    Example:
        send_alert_email("Unauthorized Access", "Unknown face detected", "unauth.jpg")
    """
    try:
        # Create email message
        msg = EmailMessage()
        msg["From"] = SENDER_EMAIL
        msg["To"] = RECEIVER_EMAIL
        msg["Subject"] = subject

        # Add timestamp to message
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        msg.set_content(f"{body}\n\nTime: {timestamp}")

        # Attach image if provided
        if image_path:
            with open(image_path, "rb") as img:
                msg.add_attachment(
                    img.read(),
                    maintype="image",
                    subtype="jpeg",
                    filename=image_path.split("/")[-1]
                )

        # Connect and send
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(SENDER_EMAIL, APP_PASSWORD)
            smtp.send_message(msg)

        print(f"📧 Email sent successfully to {RECEIVER_EMAIL}")

    except Exception as e:
        print(f"⚠️ Email sending failed: {e}")
