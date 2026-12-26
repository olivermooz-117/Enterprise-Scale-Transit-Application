"""Usage: python -m app.create_user <username> <role>"""

import sys
from getpass import getpass

from sqlalchemy.exc import IntegrityError

from .db import SessionLocal
from .models import Role, User
from .security import hash_password


def main():
    if len(sys.argv) != 3 or sys.argv[2] not in list(Role):
        sys.exit(f"{__doc__}\nRoles: {', '.join(Role)}")
    password = getpass("Password: ")
    if len(password) < 12:
        sys.exit("Use at least 12 characters")
    with SessionLocal() as session:
        session.add(
            User(
                username=sys.argv[1],
                role=sys.argv[2],
                password_hash=hash_password(password),
            )
        )
        try:
            session.commit()
        except IntegrityError:
            sys.exit(f"User {sys.argv[1]!r} already exists")
    print("User created")


if __name__ == "__main__":
    main()
