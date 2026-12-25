"""Validate all required Oracle Database 19c tables, views, triggers, procedures, and functions."""

import os
import sys
from dotenv import load_dotenv
import oracledb

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
load_dotenv()

REQUIRED_TABLES = [
    "USERS", "ADMINS", "CATEGORIES", "AUTHORS", "BOOKS", "BOOK_AUTHORS",
    "BOOK_COPIES", "BORROW_RECORDS", "RESERVATIONS", "FINES",
    "PAYMENTS", "FEEDBACK", "AUDIT_LOGS",
]
REQUIRED_VIEWS = [
    "VW_AVAILABLE_BOOKS", "VW_ACTIVE_BORROWS", "VW_OVERDUE_BORROWS", "VW_FINE_SUMMARY",
]
REQUIRED_TRIGGERS = [
    "TRG_UPDATE_COPY_STATUS", "TRG_AUDIT_BOOKS", "TRG_AUDIT_BORROW_RECORDS",
]
REQUIRED_PROCEDURES = [
    "PROC_ISSUE_BOOK", "PROC_RETURN_BOOK",
]
REQUIRED_FUNCTIONS = [
    "FN_CALCULATE_FINE",
]


def main():
    user = os.environ.get("ORACLE_USER", "").strip()
    password = os.environ.get("ORACLE_PASSWORD", "")
    dsn = os.environ.get("ORACLE_DSN", "").strip()

    if not user or not password or not dsn:
        print("ERROR: ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN must be configured in .env")
        sys.exit(1)

    errors = []
    with oracledb.connect(user=user, password=password, dsn=dsn) as conn:
        with conn.cursor() as cur:
            # Check tables
            cur.execute("SELECT TABLE_NAME FROM USER_TABLES")
            tables = {r[0] for r in cur.fetchall()}
            for t in REQUIRED_TABLES:
                status = "OK" if t in tables else "MISSING"
                print(f"[TABLE]     {t:<28} {status}")
                if status != "OK":
                    errors.append(f"Missing table: {t}")

            # Check views
            cur.execute("SELECT VIEW_NAME FROM USER_VIEWS")
            views = {r[0] for r in cur.fetchall()}
            for v in REQUIRED_VIEWS:
                status = "OK" if v in views else "MISSING"
                print(f"[VIEW]      {v:<28} {status}")
                if status != "OK":
                    errors.append(f"Missing view: {v}")

            # Check triggers
            cur.execute("SELECT TRIGGER_NAME, STATUS FROM USER_TRIGGERS")
            triggers = {r[0]: r[1] for r in cur.fetchall()}
            for trg in REQUIRED_TRIGGERS:
                status = triggers.get(trg, "MISSING")
                print(f"[TRIGGER]   {trg:<28} {status}")
                if status != "ENABLED":
                    errors.append(f"Trigger {trg} status: {status}")

            # Check procedures and functions
            cur.execute("SELECT OBJECT_NAME, OBJECT_TYPE, STATUS FROM USER_OBJECTS WHERE OBJECT_TYPE IN ('PROCEDURE', 'FUNCTION')")
            plsql = {(r[0], r[1]): r[2] for r in cur.fetchall()}
            for proc in REQUIRED_PROCEDURES:
                status = plsql.get((proc, "PROCEDURE"), "MISSING")
                print(f"[PROCEDURE] {proc:<28} {status}")
                if status != "VALID":
                    errors.append(f"Procedure {proc} status: {status}")

            for fn in REQUIRED_FUNCTIONS:
                status = plsql.get((fn, "FUNCTION"), "MISSING")
                print(f"[FUNCTION]  {fn:<28} {status}")
                if status != "VALID":
                    errors.append(f"Function {fn} status: {status}")

            # Check seed counts
            cur.execute("SELECT COLUMN_NAME FROM USER_TAB_COLUMNS WHERE TABLE_NAME = 'RESERVATIONS'")
            reservation_columns = {r[0] for r in cur.fetchall()}
            for column in ('HELD_COPY_ID', 'READY_AT', 'HOLD_EXPIRES_AT', 'BORROW_ID'):
                if column not in reservation_columns:
                    errors.append(f'Missing RESERVATIONS.{column}; run database/08_usability_upgrade.sql.')
            cur.execute("SELECT INDEX_NAME FROM USER_INDEXES WHERE INDEX_NAME = 'UQ_READY_RESERVATION_COPY'")
            if not cur.fetchone():
                errors.append('Missing unique ready-copy index; run database/08_usability_upgrade.sql.')

            # Check seed counts
            cur.execute("SELECT COUNT(*) FROM BOOKS")
            books_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM BOOK_COPIES")
            copies_count = cur.fetchone()[0]
            print(f"\nCatalogue summary: {books_count} books, {copies_count} physical copies.")

    if errors:
        print("\nVALIDATION FAILED:")
        for e in errors:
            print(f" - {e}")
        sys.exit(1)

    print("\nVALIDATION PASSED: All Oracle Database 19c objects are present and valid.")


if __name__ == "__main__":
    main()
