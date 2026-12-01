"""Create the default admin account if it does not exist.

Run from the project root:  python -m backend.scripts.seed_admin
Credentials come from ADMIN_EMAIL / ADMIN_PASSWORD in .env.
"""
from sqlalchemy import select

from backend import config
from backend.auth import hash_password
from backend.database import SessionLocal
from backend.models import Role, User


def main() -> None:
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == config.ADMIN_EMAIL)):
            print(f"Admin {config.ADMIN_EMAIL} already exists")
            return
        db.add(User(name="Admin", email=config.ADMIN_EMAIL,
                    password_hash=hash_password(config.ADMIN_PASSWORD), role=Role.admin))
        db.commit()
        print(f"Created admin {config.ADMIN_EMAIL}")


if __name__ == "__main__":
    main()
