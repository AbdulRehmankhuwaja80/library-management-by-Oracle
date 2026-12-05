"""Test Oracle Database 19c connectivity using environment configuration."""

import os
import sys
from dotenv import load_dotenv
import oracledb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
load_dotenv()


def main():
    user = os.environ.get("ORACLE_USER", "").strip()
    password = os.environ.get("ORACLE_PASSWORD", "")
    dsn = os.environ.get("ORACLE_DSN", "").strip()

    if not user or not password or not dsn:
        print("ERROR: ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN must be configured in .env")
        sys.exit(1)

    print(f"Testing Oracle 19c connection (Thin mode) to {dsn} as '{user}'...")
    try:
        with oracledb.connect(user=user, password=password, dsn=dsn) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT BANNER FROM V$VERSION WHERE ROWNUM = 1")
                banner = cur.fetchone()
                cur.execute("SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL")
                con_name = cur.fetchone()
                print("SUCCESS: Connected to Oracle Database!")
                print(f"Version  : {banner[0] if banner else 'Unknown'}")
                print(f"Container: {con_name[0] if con_name else 'Unknown'}")
    except oracledb.Error as exc:
        print(f"FAILED: Could not connect to Oracle Database 19c.\nDetails: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
