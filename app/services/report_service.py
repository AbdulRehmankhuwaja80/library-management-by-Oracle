"""Dashboard statistics, analytical reports, Chart.js datasets, CSV export, and audit logs."""

import csv
import io
from app.database import fetch_all, fetch_one, fetch_scalar


def get_user_dashboard_stats(user_id):
    return {
        "currently_borrowed": fetch_scalar(
            """
            SELECT COUNT(*) FROM BORROW_RECORDS
            WHERE USER_ID = :user_id AND RETURN_DATE IS NULL AND BORROW_STATUS IN ('Active', 'Overdue')
            """,
            {"user_id": int(user_id)},
        ),
        "pending_reservations": fetch_scalar(
            """
            SELECT COUNT(*) FROM RESERVATIONS
            WHERE USER_ID = :user_id AND RESERVATION_STATUS IN ('Pending', 'Approved', 'Ready')
            """,
            {"user_id": int(user_id)},
        ),
        "overdue_books": fetch_scalar(
            """
            SELECT COUNT(*) FROM VW_OVERDUE_BORROWS
            WHERE USER_ID = :user_id
            """,
            {"user_id": int(user_id)},
        ),
        "outstanding_fines": float(
            fetch_scalar(
                "SELECT NVL(UNPAID_AMOUNT, 0) FROM VW_FINE_SUMMARY WHERE USER_ID = :user_id",
                {"user_id": int(user_id)},
                default=0,
            )
        ),
    }


def get_admin_dashboard_stats():
    return {
        "total_users": fetch_scalar("SELECT COUNT(*) FROM USERS"),
        "total_books": fetch_scalar("SELECT COUNT(*) FROM BOOKS"),
        "total_copies": fetch_scalar("SELECT COUNT(*) FROM BOOK_COPIES"),
        "available_copies": fetch_scalar("SELECT COUNT(*) FROM BOOK_COPIES WHERE COPY_STATUS = 'Available'"),
        "borrowed_copies": fetch_scalar("SELECT COUNT(*) FROM BOOK_COPIES WHERE COPY_STATUS = 'Borrowed'"),
        "pending_reservations": fetch_scalar("SELECT COUNT(*) FROM RESERVATIONS WHERE RESERVATION_STATUS = 'Pending'"),
        "overdue_transactions": fetch_scalar("SELECT COUNT(*) FROM VW_OVERDUE_BORROWS"),
        "outstanding_fines": float(
            fetch_scalar("SELECT NVL(SUM(UNPAID_AMOUNT), 0) FROM VW_FINE_SUMMARY", default=0)
        ),
    }


def get_recent_user_registrations(limit=6):
    return fetch_all(
        """
        SELECT USER_ID, FULL_NAME, EMAIL, ACCOUNT_STATUS, CREATED_AT
        FROM USERS
        ORDER BY CREATED_AT DESC
        FETCH FIRST :lim ROWS ONLY
        """,
        {"lim": int(limit)},
    )


def get_audit_logs(action="", entity_type="", limit=100):
    clauses = ["1 = 1"]
    params = {"lim": int(limit)}
    if action:
        clauses.append("al.ACTION = :action")
        params["action"] = action
    if entity_type:
        clauses.append("al.ENTITY_TYPE = :entity_type")
        params["entity_type"] = entity_type
    where_sql = " AND ".join(clauses)
    return fetch_all(
        f"""
        SELECT al.LOG_ID, al.ACTION, al.ENTITY_TYPE, al.ENTITY_ID, al.DETAILS, al.CREATED_AT,
               adm.FULL_NAME AS ADMIN_NAME, u.FULL_NAME AS USER_NAME
        FROM AUDIT_LOGS al
        LEFT JOIN ADMINS adm ON al.ADMIN_ID = adm.ADMIN_ID
        LEFT JOIN USERS u ON al.USER_ID = u.USER_ID
        WHERE {where_sql}
        ORDER BY al.CREATED_AT DESC, al.LOG_ID DESC
        FETCH FIRST :lim ROWS ONLY
        """,
        params,
    )


def get_dashboard_charts():
    category_dist = fetch_all(
        """
        SELECT c.CATEGORY_NAME AS LABEL, COUNT(b.BOOK_ID) AS CNT
        FROM CATEGORIES c
        LEFT JOIN BOOKS b ON c.CATEGORY_ID = b.CATEGORY_ID
        GROUP BY c.CATEGORY_NAME
        ORDER BY CNT DESC, c.CATEGORY_NAME ASC
        """
    )

    monthly_borrows = fetch_all(
        """
        SELECT TO_CHAR(ISSUE_DATE, 'YYYY-MM') AS MONTH_LABEL, COUNT(*) AS CNT
        FROM BORROW_RECORDS
        WHERE ISSUE_DATE >= ADD_MONTHS(TRUNC(SYSDATE, 'MM'), -11)
        GROUP BY TO_CHAR(ISSUE_DATE, 'YYYY-MM')
        ORDER BY MONTH_LABEL ASC
        """
    )

    copy_status = fetch_all(
        """
        SELECT COPY_STATUS AS LABEL, COUNT(*) AS CNT
        FROM BOOK_COPIES
        GROUP BY COPY_STATUS
        ORDER BY COPY_STATUS
        """
    )

    fine_status = fetch_all(
        """
        SELECT FINE_STATUS AS LABEL, NVL(SUM(AMOUNT), 0) AS TOTAL_AMOUNT
        FROM FINES
        GROUP BY FINE_STATUS
        ORDER BY FINE_STATUS
        """
    )

    return {
        "category_labels": [r["label"] for r in category_dist],
        "category_counts": [int(r["cnt"]) for r in category_dist],
        "monthly_labels": [r["month_label"] for r in monthly_borrows],
        "monthly_counts": [int(r["cnt"]) for r in monthly_borrows],
        "copy_labels": [r["label"] for r in copy_status],
        "copy_counts": [int(r["cnt"]) for r in copy_status],
        "fine_labels": [r["label"] for r in fine_status],
        "fine_amounts": [float(r["total_amount"]) for r in fine_status],
    }


def generate_report(report_type, start_date=None, end_date=None):
    """Execute real Oracle queries for each of the 10 mandatory administrative reports."""
    params = {}
    date_filter_borrow = ""
    date_filter_res = ""
    date_filter_fine = ""

    if start_date:
        params["start_date"] = start_date
        date_filter_borrow += " AND br.ISSUE_DATE >= :start_date"
        date_filter_res += " AND TRUNC(r.RESERVATION_DATE) >= :start_date"
        date_filter_fine += " AND TRUNC(f.ASSESSED_AT) >= :start_date"
    if end_date:
        params["end_date"] = end_date
        date_filter_borrow += " AND br.ISSUE_DATE <= :end_date"
        date_filter_res += " AND TRUNC(r.RESERVATION_DATE) <= :end_date"
        date_filter_fine += " AND TRUNC(f.ASSESSED_AT) <= :end_date"

    if report_type == "total_books":
        title = "Total Books Catalogue Report"
        columns = ["BOOK_ID", "ISBN", "TITLE", "CATEGORY_NAME", "AUTHORS", "PUBLICATION_YEAR", "TOTAL_COPIES", "AVAILABLE_COPIES"]
        rows = fetch_all(
            "SELECT BOOK_ID, ISBN, TITLE, CATEGORY_NAME, AUTHORS, PUBLICATION_YEAR, TOTAL_COPIES, AVAILABLE_COPIES FROM VW_AVAILABLE_BOOKS ORDER BY TITLE"
        )
    elif report_type == "available_books":
        title = "Available Books Report"
        columns = ["BOOK_ID", "ISBN", "TITLE", "CATEGORY_NAME", "AUTHORS", "AVAILABLE_COPIES", "SHELF_LOCATION"]
        rows = fetch_all(
            "SELECT BOOK_ID, ISBN, TITLE, CATEGORY_NAME, AUTHORS, AVAILABLE_COPIES, SHELF_LOCATION FROM VW_AVAILABLE_BOOKS WHERE AVAILABLE_COPIES > 0 ORDER BY TITLE"
        )
    elif report_type == "issued_books":
        title = "Currently Issued Books Report"
        columns = ["BORROW_ID", "USER_NAME", "USER_EMAIL", "BOOK_TITLE", "ACCESSION_NUMBER", "ISSUE_DATE", "DUE_DATE", "DAYS_REMAINING"]
        rows = fetch_all(
            f"""
            SELECT br.BORROW_ID, u.FULL_NAME AS USER_NAME, u.EMAIL AS USER_EMAIL,
                   b.TITLE AS BOOK_TITLE, bc.ACCESSION_NUMBER,
                   br.ISSUE_DATE, br.DUE_DATE,
                   TRUNC(br.DUE_DATE) - TRUNC(SYSDATE) AS DAYS_REMAINING
            FROM BORROW_RECORDS br
            INNER JOIN USERS u ON br.USER_ID = u.USER_ID
            INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
            INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
            WHERE br.RETURN_DATE IS NULL {date_filter_borrow}
            ORDER BY br.DUE_DATE ASC
            """,
            params,
        )
    elif report_type == "overdue_books":
        title = "Overdue Books Report"
        columns = ["BORROW_ID", "USER_NAME", "USER_EMAIL", "USER_PHONE", "BOOK_TITLE", "ACCESSION_NUMBER", "DUE_DATE", "OVERDUE_DAYS"]
        rows = fetch_all(
            "SELECT BORROW_ID, USER_NAME, USER_EMAIL, USER_PHONE, BOOK_TITLE, ACCESSION_NUMBER, DUE_DATE, OVERDUE_DAYS FROM VW_OVERDUE_BORROWS ORDER BY OVERDUE_DAYS DESC"
        )
    elif report_type == "user_borrowing":
        title = "User Borrowing Statistics Report"
        columns = ["USER_ID", "FULL_NAME", "EMAIL", "ACCOUNT_STATUS", "TOTAL_BORROWS", "ACTIVE_BORROWS", "UNPAID_FINES"]
        rows = fetch_all(
            f"""
            SELECT u.USER_ID, u.FULL_NAME, u.EMAIL, u.ACCOUNT_STATUS,
                   COUNT(br.BORROW_ID) AS TOTAL_BORROWS,
                   SUM(CASE WHEN br.BORROW_ID IS NOT NULL AND br.RETURN_DATE IS NULL THEN 1 ELSE 0 END) AS ACTIVE_BORROWS,
                   NVL(vfs.UNPAID_AMOUNT, 0) AS UNPAID_FINES
            FROM USERS u
            LEFT JOIN BORROW_RECORDS br ON u.USER_ID = br.USER_ID {date_filter_borrow}
            LEFT JOIN VW_FINE_SUMMARY vfs ON u.USER_ID = vfs.USER_ID
            GROUP BY u.USER_ID, u.FULL_NAME, u.EMAIL, u.ACCOUNT_STATUS, vfs.UNPAID_AMOUNT
            ORDER BY TOTAL_BORROWS DESC, u.FULL_NAME ASC
            """,
            params,
        )
    elif report_type == "fine_collection":
        title = "Fine Collection Report"
        columns = ["FINE_ID", "USER_NAME", "BOOK_TITLE", "AMOUNT", "PAID_TOTAL", "REMAINING_AMOUNT", "FINE_STATUS", "REASON", "ASSESSED_AT", "PAID_AT"]
        rows = fetch_all(
            f"""
            SELECT f.FINE_ID, u.FULL_NAME AS USER_NAME, b.TITLE AS BOOK_TITLE,
                   f.AMOUNT, NVL(pay.PAID_TOTAL, 0) AS PAID_TOTAL,
                   CASE WHEN f.FINE_STATUS = 'Waived' THEN 0 ELSE GREATEST(f.AMOUNT - NVL(pay.PAID_TOTAL, 0), 0) END AS REMAINING_AMOUNT,
                   f.FINE_STATUS, f.REASON, f.ASSESSED_AT, f.PAID_AT
            FROM FINES f
            INNER JOIN BORROW_RECORDS br ON f.BORROW_ID = br.BORROW_ID
            INNER JOIN USERS u ON br.USER_ID = u.USER_ID
            INNER JOIN BOOK_COPIES bc ON br.COPY_ID = bc.COPY_ID
            INNER JOIN BOOKS b ON bc.BOOK_ID = b.BOOK_ID
            LEFT JOIN (SELECT FINE_ID, SUM(AMOUNT) AS PAID_TOTAL FROM PAYMENTS GROUP BY FINE_ID) pay ON pay.FINE_ID = f.FINE_ID
            WHERE 1 = 1 {date_filter_fine}
            ORDER BY f.ASSESSED_AT DESC
            """,
            params,
        )
    elif report_type == "category_books":
        title = "Category-Wise Book Report"
        columns = ["CATEGORY_NAME", "TOTAL_TITLES", "TOTAL_COPIES", "AVAILABLE_COPIES", "BORROWED_COPIES"]
        rows = fetch_all(
            """
            SELECT c.CATEGORY_NAME,
                   COUNT(DISTINCT b.BOOK_ID) AS TOTAL_TITLES,
                   NVL(SUM(vb.TOTAL_COPIES), 0) AS TOTAL_COPIES,
                   NVL(SUM(vb.AVAILABLE_COPIES), 0) AS AVAILABLE_COPIES,
                   NVL(SUM(vb.BORROWED_COPIES), 0) AS BORROWED_COPIES
            FROM CATEGORIES c
            LEFT JOIN BOOKS b ON c.CATEGORY_ID = b.CATEGORY_ID
            LEFT JOIN VW_AVAILABLE_BOOKS vb ON b.BOOK_ID = vb.BOOK_ID
            GROUP BY c.CATEGORY_NAME
            ORDER BY TOTAL_TITLES DESC, c.CATEGORY_NAME ASC
            """
        )
    elif report_type == "monthly_borrowing":
        title = "Monthly Borrowing Report"
        columns = ["BORROW_MONTH", "TOTAL_ISSUED", "RETURNED_COUNT", "ACTIVE_OR_OVERDUE"]
        rows = fetch_all(
            f"""
            SELECT TO_CHAR(br.ISSUE_DATE, 'YYYY-MM') AS BORROW_MONTH,
                   COUNT(*) AS TOTAL_ISSUED,
                   SUM(CASE WHEN br.RETURN_DATE IS NOT NULL THEN 1 ELSE 0 END) AS RETURNED_COUNT,
                   SUM(CASE WHEN br.RETURN_DATE IS NULL THEN 1 ELSE 0 END) AS ACTIVE_OR_OVERDUE
            FROM BORROW_RECORDS br
            WHERE 1 = 1 {date_filter_borrow}
            GROUP BY TO_CHAR(br.ISSUE_DATE, 'YYYY-MM')
            ORDER BY BORROW_MONTH DESC
            """,
            params,
        )
    elif report_type == "reservations":
        title = "Reservation Activity Report"
        columns = ["RESERVATION_ID", "USER_NAME", "BOOK_TITLE", "RESERVATION_STATUS", "RESERVATION_DATE", "FULFILLED_AT"]
        rows = fetch_all(
            f"""
            SELECT r.RESERVATION_ID, u.FULL_NAME AS USER_NAME, b.TITLE AS BOOK_TITLE,
                   r.RESERVATION_STATUS, r.RESERVATION_DATE, r.FULFILLED_AT
            FROM RESERVATIONS r
            INNER JOIN USERS u ON r.USER_ID = u.USER_ID
            INNER JOIN BOOKS b ON r.BOOK_ID = b.BOOK_ID
            WHERE 1 = 1 {date_filter_res}
            ORDER BY r.RESERVATION_DATE DESC
            """,
            params,
        )
    elif report_type == "most_borrowed":
        title = "Most Borrowed Books Report"
        columns = ["BOOK_ID", "ISBN", "TITLE", "CATEGORY_NAME", "TOTAL_BORROW_COUNT"]
        rows = fetch_all(
            f"""
            SELECT b.BOOK_ID, b.ISBN, b.TITLE, c.CATEGORY_NAME,
                   COUNT(br.BORROW_ID) AS TOTAL_BORROW_COUNT
            FROM BOOKS b
            INNER JOIN CATEGORIES c ON b.CATEGORY_ID = c.CATEGORY_ID
            LEFT JOIN BOOK_COPIES bc ON b.BOOK_ID = bc.BOOK_ID
            LEFT JOIN BORROW_RECORDS br ON bc.COPY_ID = br.COPY_ID {date_filter_borrow}
            GROUP BY b.BOOK_ID, b.ISBN, b.TITLE, c.CATEGORY_NAME
            ORDER BY TOTAL_BORROW_COUNT DESC, b.TITLE ASC
            """,
            params,
        )
    else:
        raise ValueError("Unsupported report type.")

    return {"title": title, "columns": columns, "rows": rows}


def export_report_csv(report_data):
    output = io.StringIO()
    writer = csv.writer(output)
    columns = report_data["columns"]
    writer.writerow(columns)
    for row in report_data["rows"]:
        writer.writerow([row.get(col.lower(), "") for col in columns])
    return output.getvalue()
