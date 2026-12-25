"""Pytest fixtures for Oracle 19c integration and Flask workflow tests."""

import uuid
import pytest
from werkzeug.security import generate_password_hash
from app import create_app
from app.config import Config
from app.database import close_pool, get_db_connection


class TestConfig(Config):
    TESTING = True
    WTF_CSRF_ENABLED = False
    FINE_PER_DAY = 10.0
    FINE_GRACE_DAYS = 0


@pytest.fixture(scope="session")
def app():
    if not (Config.ORACLE_USER and Config.ORACLE_PASSWORD and Config.ORACLE_DSN):
        pytest.skip('Oracle integration requires ORACLE_USER, ORACLE_PASSWORD, and ORACLE_DSN in .env.')
    application = create_app(TestConfig)
    yield application
    close_pool()


@pytest.fixture()
def client(app):
    return app.test_client()


@pytest.fixture()
def test_admin(app):
    """Create a temporary administrator in Oracle for testing and clean up afterwards."""
    email = f"test_admin_{uuid.uuid4().hex[:8]}@university.edu"
    pw = "AdminPass123"
    with app.app_context():
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                import oracledb
                aid_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO ADMINS (FULL_NAME, EMAIL, PASSWORD_HASH, ADMIN_ROLE, IS_ACTIVE)
                    VALUES (:name, :email, :pw, 'SuperAdmin', 1)
                    RETURNING ADMIN_ID INTO :aid
                    """,
                    {"name": "Test Admin", "email": email, "pw": generate_password_hash(pw), "aid": aid_var},
                )
                admin_id = int(aid_var.getvalue()[0])

        yield {"admin_id": admin_id, "email": email, "password": pw}

        # Cleanup dependent test records referencing this admin if any
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM AUDIT_LOGS WHERE ADMIN_ID = :aid", {"aid": admin_id})
                cur.execute("DELETE FROM PAYMENTS WHERE RECORDED_BY = :aid", {"aid": admin_id})
                cur.execute(
                    "DELETE FROM FINES WHERE BORROW_ID IN (SELECT BORROW_ID FROM BORROW_RECORDS WHERE ISSUED_BY = :aid)",
                    {"aid": admin_id},
                )
                cur.execute("DELETE FROM BORROW_RECORDS WHERE ISSUED_BY = :aid OR RECEIVED_BY = :aid", {"aid": admin_id})
                cur.execute("UPDATE RESERVATIONS SET APPROVED_BY = NULL WHERE APPROVED_BY = :aid", {"aid": admin_id})
                cur.execute("DELETE FROM ADMINS WHERE ADMIN_ID = :aid", {"aid": admin_id})


@pytest.fixture()
def unique_suffix():
    return uuid.uuid4().hex[:8]
