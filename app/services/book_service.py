"""Book catalogue, category, author, and physical copy inventory service."""

import oracledb
from app.database import fetch_all, fetch_one, fetch_scalar, get_db_connection, extract_oracle_error


# ----------------------------
# CATEGORIES CRUD
# ----------------------------
def get_categories():
    return fetch_all(
        """
        SELECT c.CATEGORY_ID, c.CATEGORY_NAME, c.DESCRIPTION,
               COUNT(b.BOOK_ID) AS BOOK_COUNT
        FROM CATEGORIES c
        LEFT JOIN BOOKS b ON c.CATEGORY_ID = b.CATEGORY_ID
        GROUP BY c.CATEGORY_ID, c.CATEGORY_NAME, c.DESCRIPTION
        ORDER BY c.CATEGORY_NAME
        """
    )


def create_category(name, description, admin_id):
    name = name.strip()
    description = (description or "").strip() or None
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cat_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO CATEGORIES (CATEGORY_NAME, DESCRIPTION)
                VALUES (:name, :description)
                RETURNING CATEGORY_ID INTO :cat_id
                """,
                {"name": name, "description": description, "cat_id": cat_id_var},
            )
            cat_id = int(cat_id_var.getvalue()[0])
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'CATEGORY_CREATED', 'CATEGORY', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": cat_id, "details": f"Created category '{name}'"},
            )
            return cat_id


def update_category(category_id, name, description, admin_id):
    name = name.strip()
    description = (description or "").strip() or None
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE CATEGORIES
                SET CATEGORY_NAME = :name, DESCRIPTION = :description
                WHERE CATEGORY_ID = :category_id
                """,
                {"name": name, "description": description, "category_id": category_id},
            )
            if cur.rowcount == 0:
                raise ValueError("Category not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'CATEGORY_UPDATED', 'CATEGORY', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": category_id, "details": f"Updated category '{name}'"},
            )


def delete_category(category_id, admin_id):
    in_use = fetch_scalar(
        "SELECT COUNT(*) FROM BOOKS WHERE CATEGORY_ID = :cid",
        {"cid": category_id},
    )
    if in_use > 0:
        raise ValueError("Cannot delete a category that still has assigned books.")
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM CATEGORIES WHERE CATEGORY_ID = :cid", {"cid": category_id})
            if cur.rowcount == 0:
                raise ValueError("Category not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'CATEGORY_DELETED', 'CATEGORY', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": category_id, "details": f"Deleted category ID {category_id}"},
            )


# ----------------------------
# AUTHORS CRUD
# ----------------------------
def get_authors():
    return fetch_all(
        """
        SELECT a.AUTHOR_ID, a.AUTHOR_NAME, a.BIOGRAPHY,
               COUNT(ba.BOOK_ID) AS BOOK_COUNT
        FROM AUTHORS a
        LEFT JOIN BOOK_AUTHORS ba ON a.AUTHOR_ID = ba.AUTHOR_ID
        GROUP BY a.AUTHOR_ID, a.AUTHOR_NAME, a.BIOGRAPHY
        ORDER BY a.AUTHOR_NAME
        """
    )


def create_author(name, biography, admin_id):
    name = name.strip()
    biography = (biography or "").strip() or None
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            auth_id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO AUTHORS (AUTHOR_NAME, BIOGRAPHY)
                VALUES (:name, :bio)
                RETURNING AUTHOR_ID INTO :auth_id
                """,
                {"name": name, "bio": biography, "auth_id": auth_id_var},
            )
            auth_id = int(auth_id_var.getvalue()[0])
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'AUTHOR_CREATED', 'AUTHOR', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": auth_id, "details": f"Created author '{name}'"},
            )
            return auth_id


def update_author(author_id, name, biography, admin_id):
    name = name.strip()
    biography = (biography or "").strip() or None
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE AUTHORS
                SET AUTHOR_NAME = :name, BIOGRAPHY = :bio
                WHERE AUTHOR_ID = :author_id
                """,
                {"name": name, "bio": biography, "author_id": author_id},
            )
            if cur.rowcount == 0:
                raise ValueError("Author not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'AUTHOR_UPDATED', 'AUTHOR', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": author_id, "details": f"Updated author '{name}'"},
            )


def delete_author(author_id, admin_id):
    in_use = fetch_scalar(
        "SELECT COUNT(*) FROM BOOK_AUTHORS WHERE AUTHOR_ID = :aid",
        {"aid": author_id},
    )
    if in_use > 0:
        raise ValueError("Cannot delete an author linked to existing books.")
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM AUTHORS WHERE AUTHOR_ID = :aid", {"aid": author_id})
            if cur.rowcount == 0:
                raise ValueError("Author not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'AUTHOR_DELETED', 'AUTHOR', :entity_id, :details)
                """,
                {"admin_id": admin_id, "entity_id": author_id, "details": f"Deleted author ID {author_id}"},
            )


# ----------------------------
# BOOKS CATALOGUE & SEARCH
# ----------------------------
def get_publication_years():
    rows = fetch_all(
        """
        SELECT DISTINCT PUBLICATION_YEAR
        FROM BOOKS
        WHERE PUBLICATION_YEAR IS NOT NULL
        ORDER BY PUBLICATION_YEAR DESC
        """
    )
    return [r["publication_year"] for r in rows]


def browse_books(search="", category_id=None, availability="", pub_year=None, page=1, per_page=12):
    """Query VW_AVAILABLE_BOOKS with parameterized filters and pagination."""
    clauses = ["1 = 1"]
    params = {}

    if search and search.strip():
        clauses.append(
            "(UPPER(TITLE) LIKE :q OR UPPER(AUTHORS) LIKE :q OR UPPER(ISBN) LIKE :q OR UPPER(CATEGORY_NAME) LIKE :q)"
        )
        params["q"] = f"%{search.strip().upper()}%"

    if category_id:
        clauses.append("CATEGORY_ID = :category_id")
        params["category_id"] = int(category_id)

    if availability == "available":
        clauses.append("AVAILABLE_COPIES > 0")
    elif availability == "unavailable":
        clauses.append("AVAILABLE_COPIES = 0")

    if pub_year:
        clauses.append("PUBLICATION_YEAR = :pub_year")
        params["pub_year"] = int(pub_year)

    where_sql = " AND ".join(clauses)
    total = fetch_scalar(f"SELECT COUNT(*) FROM VW_AVAILABLE_BOOKS WHERE {where_sql}", params)

    offset = max(0, (page - 1) * per_page)
    query_params = dict(params)
    query_params["offset"] = offset
    query_params["limit"] = per_page

    books = fetch_all(
        f"""
        SELECT BOOK_ID, ISBN, TITLE, CATEGORY_ID, CATEGORY_NAME, PUBLISHER,
               PUBLICATION_YEAR, DESCRIPTION, SHELF_LOCATION, AUTHORS,
               TOTAL_COPIES, AVAILABLE_COPIES, BORROWED_COPIES, CREATED_AT
        FROM VW_AVAILABLE_BOOKS
        WHERE {where_sql}
        ORDER BY TITLE ASC
        OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY
        """,
        query_params,
    )
    return books, int(total)


def get_book_detail(book_id):
    book = fetch_one(
        "SELECT * FROM VW_AVAILABLE_BOOKS WHERE BOOK_ID = :book_id",
        {"book_id": book_id},
    )
    if not book:
        return None

    book["author_ids"] = [
        r["author_id"]
        for r in fetch_all(
            "SELECT AUTHOR_ID FROM BOOK_AUTHORS WHERE BOOK_ID = :book_id",
            {"book_id": book_id},
        )
    ]
    book["copies"] = fetch_all(
        """
        SELECT COPY_ID, ACCESSION_NUMBER, COPY_STATUS, CONDITION_STATUS, CREATED_AT
        FROM BOOK_COPIES
        WHERE BOOK_ID = :book_id
        ORDER BY ACCESSION_NUMBER
        """,
        {"book_id": book_id},
    )
    book["feedback"] = fetch_all(
        """
        SELECT f.FEEDBACK_ID, f.USER_ID, u.FULL_NAME AS USER_NAME,
               f.RATING, f.COMMENTS, f.CREATED_AT
        FROM FEEDBACK f
        INNER JOIN USERS u ON f.USER_ID = u.USER_ID
        WHERE f.BOOK_ID = :book_id AND f.MODERATION_STATUS = 'Approved'
        ORDER BY f.CREATED_AT DESC
        """,
        {"book_id": book_id},
    )
    rating_stats = fetch_one(
        """
        SELECT ROUND(AVG(RATING), 1) AS AVG_RATING, COUNT(*) AS REVIEW_COUNT
        FROM FEEDBACK
        WHERE BOOK_ID = :book_id AND MODERATION_STATUS = 'Approved'
        """,
        {"book_id": book_id},
    )
    book["avg_rating"] = rating_stats["avg_rating"] if rating_stats else None
    book["review_count"] = rating_stats["review_count"] if rating_stats else 0
    return book


def create_book(isbn, title, category_id, author_ids, publisher, pub_year, description, shelf_location, admin_id):
    if not author_ids:
        raise ValueError("Select at least one author for the book.")
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                book_id_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO BOOKS (ISBN, TITLE, CATEGORY_ID, PUBLISHER, PUBLICATION_YEAR, DESCRIPTION, SHELF_LOCATION)
                    VALUES (:isbn, :title, :category_id, :publisher, :pub_year, :description, :shelf)
                    RETURNING BOOK_ID INTO :book_id
                    """,
                    {
                        "isbn": isbn.strip(),
                        "title": title.strip(),
                        "category_id": int(category_id),
                        "publisher": (publisher or "").strip() or None,
                        "pub_year": int(pub_year) if pub_year else None,
                        "description": (description or "").strip() or None,
                        "shelf": (shelf_location or "").strip() or None,
                        "book_id": book_id_var,
                    },
                )
                book_id = int(book_id_var.getvalue()[0])
                for aid in author_ids:
                    cur.execute(
                        "INSERT INTO BOOK_AUTHORS (BOOK_ID, AUTHOR_ID) VALUES (:bid, :aid)",
                        {"bid": book_id, "aid": int(aid)},
                    )
                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:admin_id, 'CATALOGUE_BOOK_ADDED', 'BOOK', :entity_id, :details)
                    """,
                    {
                        "admin_id": admin_id,
                        "entity_id": book_id,
                        "details": f"Added book '{title.strip()}' (ISBN: {isbn.strip()})",
                    },
                )
                return book_id
    except oracledb.IntegrityError as exc:
        msg = str(exc)
        if "UQ_BOOKS_ISBN" in msg or "ORA-00001" in msg:
            raise ValueError("A book with this ISBN already exists.") from exc
        raise ValueError(extract_oracle_error(exc)) from exc


def update_book(book_id, isbn, title, category_id, author_ids, publisher, pub_year, description, shelf_location, admin_id):
    if not author_ids:
        raise ValueError("Select at least one author for the book.")
    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE BOOKS
                    SET ISBN = :isbn,
                        TITLE = :title,
                        CATEGORY_ID = :category_id,
                        PUBLISHER = :publisher,
                        PUBLICATION_YEAR = :pub_year,
                        DESCRIPTION = :description,
                        SHELF_LOCATION = :shelf
                    WHERE BOOK_ID = :book_id
                    """,
                    {
                        "isbn": isbn.strip(),
                        "title": title.strip(),
                        "category_id": int(category_id),
                        "publisher": (publisher or "").strip() or None,
                        "pub_year": int(pub_year) if pub_year else None,
                        "description": (description or "").strip() or None,
                        "shelf": (shelf_location or "").strip() or None,
                        "book_id": int(book_id),
                    },
                )
                if cur.rowcount == 0:
                    raise ValueError("Book not found.")
                cur.execute("DELETE FROM BOOK_AUTHORS WHERE BOOK_ID = :bid", {"bid": int(book_id)})
                for aid in author_ids:
                    cur.execute(
                        "INSERT INTO BOOK_AUTHORS (BOOK_ID, AUTHOR_ID) VALUES (:bid, :aid)",
                        {"bid": int(book_id), "aid": int(aid)},
                    )
                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:admin_id, 'CATALOGUE_BOOK_EDITED', 'BOOK', :entity_id, :details)
                    """,
                    {
                        "admin_id": admin_id,
                        "entity_id": int(book_id),
                        "details": f"Updated book '{title.strip()}' (ISBN: {isbn.strip()})",
                    },
                )
    except oracledb.IntegrityError as exc:
        msg = str(exc)
        if "UQ_BOOKS_ISBN" in msg or "ORA-00001" in msg:
            raise ValueError("Another book already uses this ISBN.") from exc
        raise ValueError(extract_oracle_error(exc)) from exc


def delete_book(book_id, admin_id):
    """Delete a book only if it has no physical copies with borrowing history or active reservations."""
    borrow_count = fetch_scalar(
        """
        SELECT COUNT(*)
        FROM BORROW_RECORDS br
        INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
        WHERE bc.BOOK_ID = :bid
        """,
        {"bid": int(book_id)},
    )
    if borrow_count > 0:
        raise ValueError("Cannot delete this book because it has historical or active borrowing records.")

    res_count = fetch_scalar(
        """
        SELECT COUNT(*)
        FROM RESERVATIONS
        WHERE BOOK_ID = :bid AND RESERVATION_STATUS IN ('Pending', 'Approved', 'Ready')
        """,
        {"bid": int(book_id)},
    )
    if res_count > 0:
        raise ValueError("Cannot delete this book while pending or approved reservations exist.")

    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM RESERVATIONS WHERE BOOK_ID = :bid", {"bid": int(book_id)})
            cur.execute("DELETE FROM BOOK_COPIES WHERE BOOK_ID = :bid", {"bid": int(book_id)})
            cur.execute("DELETE FROM BOOKS WHERE BOOK_ID = :bid", {"bid": int(book_id)})
            if cur.rowcount == 0:
                raise ValueError("Book not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'CATALOGUE_BOOK_DELETED', 'BOOK', :entity_id, :details)
                """,
                {
                    "admin_id": admin_id,
                    "entity_id": int(book_id),
                    "details": f"Deleted book ID {book_id}",
                },
            )


# ----------------------------
# PHYSICAL INVENTORY (BOOK_COPIES)
# ----------------------------
def get_inventory(book_id=None, status="", search=""):
    clauses = ["1 = 1"]
    params = {}
    if book_id:
        clauses.append("bc.BOOK_ID = :book_id")
        params["book_id"] = int(book_id)
    if status:
        clauses.append("bc.COPY_STATUS = :status")
        params["status"] = status
    if search and search.strip():
        clauses.append("(UPPER(b.TITLE) LIKE :q OR UPPER(bc.ACCESSION_NUMBER) LIKE :q OR UPPER(b.ISBN) LIKE :q)")
        params["q"] = f"%{search.strip().upper()}%"

    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT bc.COPY_ID, bc.BOOK_ID, b.TITLE AS BOOK_TITLE, b.ISBN,
               c.CATEGORY_NAME, bc.ACCESSION_NUMBER, bc.COPY_STATUS,
               bc.CONDITION_STATUS, bc.CREATED_AT
        FROM BOOK_COPIES bc
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        INNER JOIN CATEGORIES c ON b.CATEGORY_ID = c.CATEGORY_ID
        WHERE {where_sql}
        ORDER BY b.TITLE ASC, bc.ACCESSION_NUMBER ASC
        """,
        params,
    )


def get_available_copies():
    return fetch_all(
        """
        SELECT bc.COPY_ID, bc.BOOK_ID, b.TITLE AS BOOK_TITLE, b.ISBN,
               bc.ACCESSION_NUMBER, bc.CONDITION_STATUS
        FROM BOOK_COPIES bc
        INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
        WHERE bc.COPY_STATUS = 'Available'
        ORDER BY b.TITLE ASC, bc.ACCESSION_NUMBER ASC
        """
    )


def add_book_copy(book_id, accession_number, condition_status, admin_id):
    acc = accession_number.strip().upper()
    copy_status = "Damaged" if condition_status in ("Damaged", "Lost") else "Available"
    if condition_status == "Lost":
        copy_status = "Lost"

    try:
        with get_db_connection(commit=True) as conn:
            with conn.cursor() as cur:
                copy_id_var = cur.var(oracledb.NUMBER)
                cur.execute(
                    """
                    INSERT INTO BOOK_COPIES (BOOK_ID, ACCESSION_NUMBER, COPY_STATUS, CONDITION_STATUS)
                    VALUES (:book_id, :acc, :copy_status, :cond)
                    RETURNING COPY_ID INTO :copy_id
                    """,
                    {
                        "book_id": int(book_id),
                        "acc": acc,
                        "copy_status": copy_status,
                        "cond": condition_status,
                        "copy_id": copy_id_var,
                    },
                )
                copy_id = int(copy_id_var.getvalue()[0])
                cur.execute(
                    """
                    INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                    VALUES (:admin_id, 'COPY_ADDED', 'BOOK_COPY', :entity_id, :details)
                    """,
                    {
                        "admin_id": admin_id,
                        "entity_id": copy_id,
                        "details": f"Registered copy {acc} for book ID {book_id} (Condition: {condition_status})",
                    },
                )
                return copy_id
    except oracledb.IntegrityError as exc:
        if "UQ_BOOK_COPIES_ACCESSION" in str(exc) or "ORA-00001" in str(exc):
            raise ValueError(f"Accession number '{acc}' already exists.") from exc
        raise ValueError(extract_oracle_error(exc)) from exc


def update_book_copy(copy_id, copy_status, condition_status, admin_id):
    with get_db_connection(commit=True) as conn:
        with conn.cursor() as cur:
            cur.execute('SELECT COPY_STATUS FROM BOOK_COPIES WHERE COPY_ID = :cid FOR UPDATE', {'cid': int(copy_id)})
            if not cur.fetchone():
                raise ValueError('Book copy not found.')
            cur.execute("SELECT COUNT(*) FROM RESERVATIONS WHERE HELD_COPY_ID = :cid AND RESERVATION_STATUS = 'Ready'", {'cid': int(copy_id)})
            if cur.fetchone()[0]:
                raise ValueError('This copy is held for collection. Cancel the reservation before changing it.')
            cur.execute("SELECT COUNT(*) FROM BORROW_RECORDS WHERE COPY_ID = :cid AND RETURN_DATE IS NULL AND BORROW_STATUS IN ('Active', 'Overdue')", {'cid': int(copy_id)})
            active_borrow = cur.fetchone()[0]
            if not active_borrow and copy_status in ('Borrowed', 'Reserved'):
                raise ValueError('Use the circulation or reservation screen to lend or hold a copy.')
            if active_borrow and (copy_status != 'Borrowed' or condition_status in ('Damaged', 'Lost')):
                raise ValueError('Process the return before changing a borrowed copy’s status or condition.')
            if condition_status == 'Lost':
                copy_status = 'Lost'
            elif condition_status == 'Damaged' and copy_status == 'Available':
                copy_status = 'Damaged'
            cur.execute(
                """
                UPDATE BOOK_COPIES
                SET COPY_STATUS = :copy_status, CONDITION_STATUS = :cond
                WHERE COPY_ID = :copy_id
                """,
                {"copy_status": copy_status, "cond": condition_status, "copy_id": int(copy_id)},
            )
            if cur.rowcount == 0:
                raise ValueError("Book copy not found.")
            cur.execute(
                """
                INSERT INTO AUDIT_LOGS (ADMIN_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
                VALUES (:admin_id, 'COPY_UPDATED', 'BOOK_COPY', :entity_id, :details)
                """,
                {
                    "admin_id": admin_id,
                    "entity_id": int(copy_id),
                    "details": f"Updated copy ID {copy_id} to status '{copy_status}', condition '{condition_status}'",
                },
            )
