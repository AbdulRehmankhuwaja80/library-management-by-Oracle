"""Oracle Database 19c connection pool and query execution utilities."""

from contextlib import contextmanager
from threading import Lock
import oracledb
from flask import current_app


class DatabaseConfigurationError(RuntimeError):
    """Raised when required Oracle configuration is missing."""


class DatabaseConnectionError(RuntimeError):
    """Raised when connecting to Oracle Database 19c fails."""


_pool = None
_pool_lock = Lock()


def init_pool(app):
    """Initialize a reusable python-oracledb Thin-mode connection pool."""
    global _pool
    user = app.config.get("ORACLE_USER")
    password = app.config.get("ORACLE_PASSWORD")
    dsn = app.config.get("ORACLE_DSN")
    pool_min = app.config.get("ORACLE_POOL_MIN", 2)
    pool_max = app.config.get("ORACLE_POOL_MAX", 10)

    if not user or not password or not dsn:
        raise DatabaseConfigurationError(
            "Missing Oracle Database 19c credentials. Ensure ORACLE_USER, "
            "ORACLE_PASSWORD, and ORACLE_DSN are set in your .env file."
        )

    try:
        _pool = oracledb.create_pool(
            user=user,
            password=password,
            dsn=dsn,
            min=pool_min,
            max=pool_max,
            increment=1,
        )
    except oracledb.Error as exc:
        raise DatabaseConnectionError(
            f"Unable to connect to Oracle Database 19c at DSN '{dsn}'. "
            f"Verify the database service, listener, and credentials. Details: {exc}"
        ) from exc

    return _pool


def get_pool():
    """Return the active Oracle connection pool, initializing lazily if needed."""
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                init_pool(current_app)
    return _pool


def close_pool():
    """Close the Oracle connection pool cleanly."""
    global _pool
    if _pool is not None:
        try:
            _pool.close(force=True)
        finally:
            _pool = None


@contextmanager
def get_db_connection(commit=False):
    """Context manager yielding a pooled Oracle connection with commit/rollback handling."""
    pool = get_pool()
    conn = None
    try:
        conn = pool.acquire()
        yield conn
        if commit:
            conn.commit()
    except Exception:
        if conn is not None:
            try:
                conn.rollback()
            except oracledb.Error:
                pass
        raise
    finally:
        if conn is not None:
            pool.release(conn)


def rows_to_dicts(cursor):
    """Convert cursor result rows into a list of lowercase-keyed dictionaries."""
    columns = [col[0].lower() for col in cursor.description]
    return [dict(zip(columns, row)) for row in cursor.fetchall()]


def row_to_dict(cursor):
    """Convert a single cursor result row into a lowercase-keyed dictionary or None."""
    row = cursor.fetchone()
    if row is None:
        return None
    columns = [col[0].lower() for col in cursor.description]
    return dict(zip(columns, row))


def fetch_all(sql, params=None):
    """Execute a SELECT query and return a list of dictionaries."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            return rows_to_dicts(cur)


def fetch_one(sql, params=None):
    """Execute a SELECT query and return a single dictionary or None."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            return row_to_dict(cur)


def fetch_scalar(sql, params=None, default=0):
    """Execute a query returning a single scalar value."""
    with get_db_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            row = cur.fetchone()
            return row[0] if row and row[0] is not None else default


def execute_dml(sql, params=None):
    """Execute an INSERT, UPDATE, or DELETE statement and commit."""
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params or {})
            return cur.rowcount


def extract_oracle_error(exc):
    """Return a clean user-facing error message from an Oracle PL/SQL exception."""
    msg = str(exc)
    if "ORA-20" in msg:
        # Extract the custom RAISE_APPLICATION_ERROR message
        lines = msg.splitlines()
        first = lines[0]
        if ":" in first:
            parts = first.split(":", 1)
            return parts[1].strip()
    current_app.logger.warning("Oracle operation failed: %s", msg)
    if "ORA-00001" in msg:
        return "This entry already exists. Please check the details and try again."
    if "ORA-02292" in msg:
        return "This record is still in use and cannot be deleted."
    if "ORA-02290" in msg:
        return "Please check the values and try again. One or more values are not allowed."
    return "We couldn't save this change. Please try again or contact the library desk."
