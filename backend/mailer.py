import os, smtplib
from email.message import EmailMessage

def send_verification(to: str, link: str) -> bool:
    """Send the confirmation email. With no SMTP_HOST set, print the link in the server terminal (local dev)."""
    host = os.getenv("SMTP_HOST")
    if not host:
        print(f"\n[DEV] Verification link for {to}: {link}\n", flush=True); return False
    try:
        m = EmailMessage(); m["Subject"] = "Verify your Lakshya account"
        m["From"] = os.getenv("MAIL_FROM", os.getenv("SMTP_USER", "")); m["To"] = to
        m.set_content(f"Welcome to Lakshya.\n\nConfirm your email address:\n{link}\n\nThis link works for 24 hours. If you did not sign up, ignore this email.")
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as s:
            s.starttls(); s.login(os.getenv("SMTP_USER", ""), os.getenv("SMTP_PASS", "")); s.send_message(m)
        return True
    except Exception as e:
        print(f"[MAIL ERROR] {e}\n[DEV] Verification link for {to}: {link}", flush=True); return False
