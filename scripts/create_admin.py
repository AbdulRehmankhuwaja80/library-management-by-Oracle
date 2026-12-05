"""Securely create an administrator account in Oracle Database 19c."""

import argparse
import getpass
import os
import sys
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash
import oracledb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
load_dotenv()


def create_admin(full_name: str, email: str, password: str, role: str):
    user = os.environ.get("ORACLE_USER", "").strip()
    db_password = os.environ.get("ORACLE_PASSWORD", "")
    dsn = os.environ.get("ORACLE_DSN", "").strip()

    if not user or not db_password or not dsn:
        print("ERROR: ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN must be set in .env")
        sys.exit(1)

    if len(password) < 8:
        print("ERROR: Password must be at least 8 characters long.")
        sys.exit(1)

    pw_hash = generate_password_hash(password)

    with oracledb.connect(user=user, password=db_password, dsn=dsn) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM ADMINS WHERE LOWER(EMAIL) = LOWER(:email)", {"email": email})
            if cur.fetchone()[0] > 0:
                print(f"ERROR: An administrator with email '{email}' already exists.")
                sys.exit(1)

            cur.execute(
                """
                INSERT INTO ADMINS (FULL_NAME, EMAIL, PASSWORD_HASH, ADMIN_ROLE, IS_ACTIVE)
                VALUES (:full_name, :email, :pw_hash, :role, 1)
                """,
                {
                    "full_name": full_name.strip(),
                    "email": email.strip().lower(),
                    "pw_hash": pw_hash,
                    "role": role,
                },
            )
        conn.commit()
    print(f"SUCCESS: Administrator '{email.strip().lower()}' ({role}) created.")


def main():
    parser = argparse.ArgumentParser(description="Create a Library Management System Administrator")
    parser.add_argument("--name", help="Administrator full name")
    parser.add_argument("--email", help="Administrator email address")
    parser.add_argument("--role", default="SuperAdmin", choices=["SuperAdmin", "Librarian", "Assistant"],
                        help="Administrator role (default: SuperAdmin)")
    parser.add_argument("--password-env", help="Environment variable holding password (for non-interactive setup)")
    args = parser.parse_args()

    full_name = args.name or input("Full Name: ").strip()
    email = args.email or input("Email Address: ").strip()

    if args.password_env:
        password = os.environ.get(args.password_env, "")
        if not password:
            print(f"ERROR: Environment variable '{args.password_env}' is empty.")
            sys.exit(1)
    else:
        password = getpass.getpass("Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm Password: ")
        if password != confirm:
            print("ERROR: Passwords do not match.")
            sys.exit(1)

    if not full_name or not email:
        print("ERROR: Full name and email are required.")
        sys.exit(1)

    create_admin(full_name, email, password, args.role)


if __name__ == "__main__":
    main()
