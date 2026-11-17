"""Create an admin account, or promote an existing one.

    cd backend
    ADMIN_PASSWORD='a long password' python -m scripts.seed_admin --email you@college.edu --name "Your Name"

If ADMIN_PASSWORD is not set the script asks for it. The password is never printed.
"""
import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.db import SessionLocal
from app.core.model_loader import load_models
from app.core.security import hash_password
from app.models.student.user import User


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()

    password = os.environ.get("ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    if len(password) < 12:
        print("Use at least 12 characters for an admin password.", file=sys.stderr)
        return 1

    load_models()
    email = args.email.strip().lower()
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role, user.is_active, user.password_hash = "admin", True, hash_password(password)
            action = "Promoted existing account"
        else:
            user = User(name=args.name.strip(), email=email, usn=None, role="admin", password_hash=hash_password(password))
            db.add(user)
            action = "Created admin"
        db.commit()
    print(f"{action}: {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
