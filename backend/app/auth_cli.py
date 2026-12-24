"""Interactively provision a recruiter or administrator account."""

from getpass import getpass

from sqlalchemy import select

from backend.app.database.database import SessionLocal
from backend.app.database.init_db import init_db
from backend.app.database.models import User
from backend.app.security import hash_password


def main():
    init_db()
    email = input("Recruiter email: ").strip().lower()
    full_name = input("Full name: ").strip()
    role = input("Role [recruiter/admin]: ").strip().lower() or "recruiter"
    if role not in {"recruiter", "admin"}:
        raise SystemExit("Role must be recruiter or admin.")
    password = getpass("Password (12+ characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords did not match.")

    db = SessionLocal()
    try:
        if db.scalar(select(User).where(User.email == email)):
            raise SystemExit("A user with that email already exists.")
        user = User(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )
        db.add(user)
        db.commit()
        print(f"Created {role} account for {email}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
