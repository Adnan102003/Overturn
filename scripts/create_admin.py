"""Secure administrator account creator (never uses hardcoded passwords)."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from apps.api.config import load_settings
from apps.api.services.bootstrap import ensure_default_workspace_for_user, seed_roles_and_defaults
from packages.core.db import get_session_factory, init_db
from packages.core.enums import UserRole
from packages.core.models import User
from packages.security.passwords import hash_password, validate_password_strength


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or promote an Overturn administrator account.")
    parser.add_argument("--email", required=True, help="Administrator email address")
    parser.add_argument("--name", default="Overturn Administrator", help="Full display name")
    parser.add_argument(
        "--password-env",
        default="OVERTURN_ADMIN_PASSWORD",
        help="Environment variable holding password (otherwise prompted securely).",
    )
    args = parser.parse_args()

    password = os.environ.get(args.password_env, "").strip()
    if not password:
        password = getpass.getpass("Enter administrator password (min 8 chars, letters + digits): ")
        confirm = getpass.getpass("Confirm administrator password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.", file=sys.stderr)
            sys.exit(1)

    ok, msg = validate_password_strength(password)
    if not ok:
        print(f"ERROR: {msg}", file=sys.stderr)
        sys.exit(1)

    settings = load_settings()
    init_db(settings.database_url)
    factory = get_session_factory(settings.database_url)
    email = args.email.strip().lower()

    with factory() as db:
        seed_roles_and_defaults(db, operating_mode=settings.operating_mode)
        user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
        if user is None:
            user = User(
                email=email,
                full_name=args.name.strip(),
                password_hash=hash_password(password),
                global_role=UserRole.ADMIN.value,
                is_active=True,
            )
            db.add(user)
            db.flush()
            action = "created"
        else:
            user.global_role = UserRole.ADMIN.value
            user.password_hash = hash_password(password)
            user.is_active = True
            action = "updated"
        ws = ensure_default_workspace_for_user(db, user)
        db.commit()
        print(f"Administrator account {action}: {user.email} (workspace: {ws.id})")


if __name__ == "__main__":
    main()
