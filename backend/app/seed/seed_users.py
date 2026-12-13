"""Create local ShopNova demo accounts without publishing or resetting passwords."""

import os
from pathlib import Path
from secrets import token_urlsafe

from bcrypt import checkpw, gensalt, hashpw
from dotenv import dotenv_values
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_engine, init_db
from ..models import User
from .common import shopnova_id

ROLES = ("agent", "admin", "viewer")
CREDENTIALS = Path(__file__).resolve().parents[2] / ".demo.env"


def main() -> None:
    init_db()
    if not CREDENTIALS.exists():
        with open(CREDENTIALS, "x", opener=lambda path, flags: os.open(path, flags, 0o600)) as file:
            for role in ROLES:
                file.write(f"{role.upper()}_PASSWORD={token_urlsafe(24)}\n")
    passwords = dotenv_values(CREDENTIALS)
    with Session(get_engine()) as db, db.begin():
        tenant_id = shopnova_id(db)
        for role in ROLES:
            email = f"{role}@shopnova.example"
            password = passwords[f"{role.upper()}_PASSWORD"]
            if not password:
                raise ValueError(f"Missing local password for {email}")
            user = db.scalar(select(User).filter_by(tenant_id=tenant_id, email=email))
            if user is None:
                db.add(
                    User(
                        tenant_id=tenant_id,
                        email=email,
                        role=role,
                        hashed_password=hashpw(password.encode(), gensalt()).decode(),
                    )
                )
            elif user.role != role or not checkpw(password.encode(), user.hashed_password.encode()):
                raise ValueError(
                    f"Existing account differs from local demo credentials for {email}"
                )
    print("Local ShopNova accounts ready. Passwords are in backend/.demo.env.")


if __name__ == "__main__":
    main()
