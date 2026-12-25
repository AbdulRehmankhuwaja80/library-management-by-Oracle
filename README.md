# Library Management System — Flask + Oracle Database 19c

Open **http://127.0.0.1:5000/** after starting the app. This is the single entry page
for **Member Login**, **Create Account**, and **Admin Login**. Public entry and login
forms work before database setup; signing in and library operations require Oracle.

The usability update adds a searchable card catalogue, mobile navigation, live in-app
updates, reservation progress, physical-copy collection holds, searchable circulation
forms, staff permissions, and correct balances after partial payments and waivers.
See [IMPLEMENTATION_REPORT.md](IMPLEMENTATION_REPORT.md) for the full change and test report.

**Existing Oracle installation:** run `database/08_usability_upgrade.sql` using SQL
Developer's **Run Script (F5)** or SQL*Plus before using the updated member/staff pages.
The migration preserves existing records. Oracle DDL commits implicitly, so use your
normal schema backup procedure first. Fresh installations can run the updated `01..07`
scripts in their existing order and do not need `08`.

Run without Oracle to check the public entry page:

```powershell
.\.venv\Scripts\python.exe run.py
```

Run tests (Oracle tests report a skip when credentials are not configured):

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

A full-stack, database-driven web application built with **Python Flask** and **Oracle Database 19c** (`python-oracledb` Thin mode), migrating and transforming the original desktop Tkinter + Microsoft SQL Server prototype into a modular, multi-role, academic-grade Library Management System.

---

## 1. Project Introduction

This application modernizes an existing single-user Tkinter desktop Library Management System ([AbdulRehmankhuwaja80/Library-Management-System](https://github.com/AbdulRehmankhuwaja80/Library-Management-System)) into a responsive, role-based web platform powered by **Oracle Database 19c**.

### Legacy Migration Assessment (`thinker.py` → Flask + Oracle 19c)
| Legacy Component | Original Implementation | New Flask + Oracle 19c Implementation |
|---|---|---|
| **UI Layer** | Python Tkinter desktop GUI (`LibraryApp`) | Responsive HTML5, CSS3, Bootstrap 5, Jinja2, JavaScript, Chart.js |
| **Database Engine** | Microsoft SQL Server via `pyodbc` | Oracle Database 19c via `oracledb` (Thin mode) connection pool |
| **Authentication** | Plaintext `Users(username, password)` | Separate `USERS` and `ADMINS` tables with Werkzeug `pbkdf2:sha256` hashing & Flask sessions |
| **Catalogue & Copies** | Single `Books(book_id, title, available)` table | Normalized 3NF schema (`CATEGORIES`, `AUTHORS`, `BOOKS`, `BOOK_AUTHORS`, `BOOK_COPIES`) |
| **Circulation** | `return_book_db` deleted rows from `Issued`, losing history | Persistent `BORROW_RECORDS` history, `PROC_ISSUE_BOOK`, `PROC_RETURN_BOOK`, `TRG_UPDATE_COPY_STATUS` |
| **Fines & Reservations** | Not present | `RESERVATIONS`, `FINES`, `PAYMENTS`, and `FN_CALCULATE_FINE` |
| **Audit & Analytics** | Not present | Immutable `AUDIT_LOGS`, triggers, 10 reports, Chart.js, and CSV export |

---

## 2. Project Objectives

1. Provide separate, role-protected **Member** and **Administrator** web interfaces.
2. Demonstrate relational database design normalized to **1NF, 2NF, and 3NF** on **Oracle Database 19c**.
3. Implement real SQL `JOIN`s, Oracle Views, Triggers, Stored Procedures, Stored Functions, Constraints, and Transactions.
4. Model realistic library circulation workflows: reservations, approval, physical copy issuance, overdue fine calculation, and payment tracking.
5. Enforce security best practices: hashed passwords, CSRF protection, parameterized bind queries, and environment-based credentials.

---

## 3. Main Features

- **17+ Distinct Functional Screens** across Member and Admin portals.
- **Physical Copy Tracking**: Books support multiple physical copies (`BOOK_COPIES`), each with a unique `ACCESSION_NUMBER` and independent `COPY_STATUS` / `CONDITION_STATUS`.
- **PL/SQL Circulation Engine**: Issuing and returning books execute `PROC_ISSUE_BOOK` and `PROC_RETURN_BOOK` with row-level locking (`FOR UPDATE`).
- **Automated Fine Policy**: `FN_CALCULATE_FINE` calculates overdue charges consistently from `FINE_PER_DAY` and `FINE_GRACE_DAYS`.
- **Live Analytics & Reporting**: Real-time Oracle queries power Chart.js visualizations and 10 downloadable CSV reports.
- **Read-only Audit Interface**: Triggers and services log catalogue, circulation, reservation, user, and fine events into `AUDIT_LOGS`. The web interface does not edit audit records; database administrators still control the underlying table.

---

## 4. User Modules (6 Modules)

1. **User Registration & Login** (`/auth/register`, `/auth/login`, `/auth/logout`): Account creation with email uniqueness, password strength checks, Werkzeug hashing, and session management.
2. **User Dashboard & Profile** (`/user/dashboard`, `/user/profile`): Live counts of borrowed books, active reservations, overdue loans, and unpaid fines; profile editing and password updates.
3. **Book Catalogue & Category Browsing** (`/user/books`, `/user/books/<id>`): Paginated catalogue backed by `VW_AVAILABLE_BOOKS`, category filters, copy availability, and book details.
4. **Advanced Search & Filtering** (`/user/search`): Parameterized Oracle search across title, author, ISBN, category, availability, and publication year.
5. **Reservations & Borrowing Requests** (`/user/reservations`): Submit requests, reserve unavailable books, filter by status, and cancel pending requests.
6. **My Library, History, Fines & Feedback** (`/user/borrowings`, `/user/fines`, `/user/feedback`): Active loans, return requests, full borrowing history, read-only fine breakdown, and book ratings/reviews.

---

## 5. Admin Modules (6 Modules)

1. **Admin Dashboard** (`/admin/dashboard`): 8 live Oracle KPIs, Chart.js monthly borrowing & category charts, recent transactions, and audit stream.
2. **User Management** (`/admin/users`, `/admin/users/<id>`): Search, register, edit, activate/deactivate members, and inspect borrowing/fine history.
3. **Book Catalogue Management** (`/admin/books`, `/admin/categories`, `/admin/authors`): Full CRUD for books, categories, and authors with multi-author assignment and deletion protection.
4. **Inventory & Book Copy Management** (`/admin/inventory`): Register unique accession numbers, filter copies, and update condition/status (`Available`, `Borrowed`, `Damaged`, `Lost`).
5. **Circulation, Reservation & Fine Management** (`/admin/circulation`, `/admin/reservations`, `/admin/fines`): Issue copies (`PROC_ISSUE_BOOK`), return copies (`PROC_RETURN_BOOK`), approve/reject reservations, and record/waive fine payments.
6. **Reports, Analytics & Audit Logs** (`/admin/reports`, `/admin/audit-logs`): 10 date-filterable reports, Chart.js graphs, CSV exports, and read-only audit trail.

---

## 6. Technology Stack

- **Backend**: Python 3.11+, Flask, Flask-WTF (CSRF), Werkzeug Security, `oracledb` (`python-oracledb` Thin mode), `python-dotenv`
- **Database**: Oracle Database 19c + PL/SQL
- **Frontend**: HTML5, CSS3, Bootstrap 5, Bootstrap Icons, JavaScript, Jinja2, Chart.js
- **Testing**: `pytest`

---

## 7. Application Architecture

```
Library-Management-System/
├── app/
│   ├── __init__.py          # Flask app factory, CSRF, Oracle pool init, error handlers
│   ├── config.py            # Environment-driven configuration
│   ├── database.py          # Reusable python-oracledb pool & query helpers
│   ├── auth/                # Authentication blueprint & role decorators
│   ├── user/                # Member routes & WTForms
│   ├── admin/               # Administrator routes & WTForms
│   ├── services/            # Modular business logic & Oracle SQL/PL-SQL calls
│   ├── templates/           # Jinja2 templates (auth/, user/, admin/, errors/)
│   └── static/              # Custom CSS & JS
├── database/                # Numbered Oracle 19c SQL & PL/SQL scripts (01..07)
├── scripts/                 # test_connection.py, create_admin.py, validate_database.py
├── tests/                   # Pytest Oracle integration & workflow suite
├── .env.example
├── .gitignore
├── pytest.ini
├── requirements.txt
└── run.py
```

---

## 8. Database Schema Overview (13 Tables)

1. `USERS` — Library member accounts (`USER_ID` PK, `EMAIL` UNIQUE)
2. `ADMINS` — Staff accounts (`ADMIN_ID` PK, `EMAIL` UNIQUE, `ADMIN_ROLE`)
3. `CATEGORIES` — Book categories (`CATEGORY_ID` PK, `CATEGORY_NAME` UNIQUE)
4. `AUTHORS` — Book authors (`AUTHOR_ID` PK)
5. `BOOKS` — Catalogue titles (`BOOK_ID` PK, `ISBN` UNIQUE, `CATEGORY_ID` FK)
6. `BOOK_AUTHORS` — Many-to-many junction (`(BOOK_ID, AUTHOR_ID)` composite PK)
7. `BOOK_COPIES` — Physical copies (`COPY_ID` PK, `BOOK_ID` FK, `ACCESSION_NUMBER` UNIQUE)
8. `BORROW_RECORDS` — Circulation transactions (`BORROW_ID` PK, FKs to `USERS`, `BOOK_COPIES`, `ADMINS`)
9. `RESERVATIONS` — Member book requests (`RESERVATION_ID` PK, FKs to `USERS`, `BOOKS`, `ADMINS`)
10. `FINES` — Overdue assessments (`FINE_ID` PK, `BORROW_ID` FK UNIQUE)
11. `PAYMENTS` — Payment transactions (`PAYMENT_ID` PK, `FINE_ID` FK, `RECORDED_BY` FK)
12. `FEEDBACK` — Ratings & reviews (`FEEDBACK_ID` PK, `USER_ID` FK, `BOOK_ID` FK)
13. `AUDIT_LOGS` — Activity log (`LOG_ID` PK, optional `ADMIN_ID`/`USER_ID` FKs)

---

## 9. Entity Relationships

- **1:N** `CATEGORIES` → `BOOKS`
- **M:N** `BOOKS` ↔ `AUTHORS` via `BOOK_AUTHORS`
- **1:N** `BOOKS` → `BOOK_COPIES`
- **1:N** `USERS` → `BORROW_RECORDS`, `RESERVATIONS`, `FEEDBACK`
- **1:N** `BOOK_COPIES` → `BORROW_RECORDS`
- **1:1 (optional)** `BORROW_RECORDS` → `FINES`
- **1:N** `FINES` → `PAYMENTS`
- **1:N** `ADMINS` → `BORROW_RECORDS` (`ISSUED_BY`, `RECEIVED_BY`), `RESERVATIONS` (`APPROVED_BY`), `PAYMENTS` (`RECORDED_BY`)

---

## 10. Database Normalization Explanation

- **First Normal Form (1NF)**: Every table has atomic columns and a defined primary key; multi-valued author lists are eliminated via `BOOK_AUTHORS`, and multiple copies are modeled as individual rows in `BOOK_COPIES`.
- **Second Normal Form (2NF)**: Every non-key attribute is fully functionally dependent on the entire primary key (for example, `BOOK_AUTHORS` holds only the composite key `(BOOK_ID, AUTHOR_ID)` with no partial dependencies).
- **Third Normal Form (3NF)**: Transitive dependencies are removed by separating `CATEGORIES`, `AUTHORS`, `FINES`, and `PAYMENTS` into dedicated tables referenced by foreign keys rather than repeating category descriptions or fine/payment details inside `BOOKS` or `BORROW_RECORDS`.

---

## 11. SQL & PL/SQL Concepts Implemented

- **CRUD Operations**: Users, Books, Authors, Categories, Book Copies, Reservations, Feedback.
- **SQL Joins**: `INNER JOIN`, `LEFT JOIN`, multi-table joins across `USERS`, `BORROW_RECORDS`, `BOOK_COPIES`, `BOOKS`, `CATEGORIES`, `FINES`, plus `LISTAGG` and aggregate queries.
- **Database Views** (`03_views.sql`): `VW_AVAILABLE_BOOKS`, `VW_ACTIVE_BORROWS`, `VW_OVERDUE_BORROWS`, `VW_FINE_SUMMARY`.
- **Database Triggers** (`04_triggers.sql`):
  - `TRG_UPDATE_COPY_STATUS` — Automatically syncs `BOOK_COPIES.COPY_STATUS` on loan issue and return (respecting `Damaged`/`Lost`).
  - `TRG_AUDIT_BOOKS` — Logs `BOOKS` inserts, updates, and deletes to `AUDIT_LOGS`.
  - `TRG_AUDIT_BORROW_RECORDS` — Logs issuance and return transactions to `AUDIT_LOGS`.
- **Stored Procedures** (`05_procedures.sql`):
  - `PROC_ISSUE_BOOK` — Validates member status, admin status, copy lock (`FOR UPDATE`), due date, optional reservation fulfillment, and inserts `BORROW_RECORDS`.
  - `PROC_RETURN_BOOK` — Locks loan row, records return date, updates condition, invokes `FN_CALCULATE_FINE`, and inserts `FINES` when overdue.
- **Stored Function** (`06_functions.sql`):
  - `FN_CALCULATE_FINE` — Reusable fine computation from due date, return date, daily rate, and grace period.
- **Constraints** (`02_constraints.sql`): Primary keys, Foreign keys, `UNIQUE`, `NOT NULL`, `CHECK` constraints, and function-based unique indexes preventing duplicate active loans/reservations.

---

## 12. Installation & Python Environment Setup

```powershell
# 1. Open project folder
cd "Library-Management-System"

# 2. Create virtual environment
python -m venv .venv

# 3. Activate virtual environment (Windows PowerShell)
.\.venv\Scripts\Activate.ps1

# 4. Install dependencies
pip install -r requirements.txt
```

---

## 13. Oracle Database 19c Configuration & SQL Execution Order

1. Ensure your Oracle 19c service and TNS listener are running.
   The application schema needs `CREATE SESSION`, `CREATE TABLE`, `CREATE SEQUENCE`,
   `CREATE VIEW`, `CREATE TRIGGER`, and `CREATE PROCEDURE`, plus a quota on its data
   tablespace. `CREATE SEQUENCE` is required for the identity columns. Open the
   application pluggable database before connecting and use its registered listener
   port/service (the verified local setup uses `localhost:1521/orclpdb`).
2. Create a `.env` file from `.env.example` and configure your actual Oracle 19c credentials and DSN:
   ```ini
   FLASK_SECRET_KEY=replace-with-a-long-random-secret
   FLASK_DEBUG=False
   ORACLE_USER=library_app
   ORACLE_PASSWORD=your_oracle_password
   ORACLE_DSN=localhost:1521/orclpdb
   ORACLE_POOL_MIN=2
   ORACLE_POOL_MAX=10
   FINE_PER_DAY=10
   FINE_GRACE_DAYS=0
   DEFAULT_BORROW_DAYS=14
   ```
   *(Replace `localhost:1521/orclpdb` with your machine's actual listener port and service name.)*

3. In **Oracle SQL Developer** (connected as your Oracle 19c application schema) or **SQL\*Plus**, run the scripts in this exact order:
   1. `database/01_schema.sql`
   2. `database/02_constraints.sql`
   3. `database/03_views.sql`
   4. `database/04_triggers.sql`
   5. `database/05_procedures.sql`
   6. `database/06_functions.sql`
   7. `database/07_seed_data.sql`

4. Verify connectivity and database objects:
   ```powershell
   python scripts/test_connection.py
   python scripts/validate_database.py
   ```

---

## 14. Administrator Account Creation

Seed scripts intentionally contain **no hardcoded administrator credentials**. Create an admin interactively:

```powershell
python scripts/create_admin.py
```

Or specify arguments:

```powershell
python scripts/create_admin.py --name "Head Librarian" --email "admin@university.edu" --role SuperAdmin
```

---

## 15. Running the Application

```powershell
python run.py
```

- **Member Login**: `http://127.0.0.1:5000/auth/login`
- **Member Registration**: `http://127.0.0.1:5000/auth/register`
- **Admin Login**: `http://127.0.0.1:5000/admin/login`

---

## 16. Testing Instructions

Run the pytest suite against your configured Oracle Database 19c instance:

```powershell
python -m pytest -v
```

---

## 17. Common Errors and Solutions

| Error | Cause | Solution |
|---|---|---|
| `DPY-6005` / `ORA-12514` | Wrong DSN host, port, or service name | Check `lsnrctl status` and update `ORACLE_DSN` in `.env` |
| `ORA-01017` | Invalid Oracle username or password | Verify `ORACLE_USER` and `ORACLE_PASSWORD` in `.env` |
| `ORA-02292` on book delete | Book has borrowing history or copies | Expected integrity protection; historical borrowing records cannot be orphaned |
| `PROC_RETURN_BOOK` invalid | Ran `05_procedures.sql` without running `06_functions.sql` | Execute `06_functions.sql` (which creates `FN_CALCULATE_FINE` and recompiles `PROC_RETURN_BOOK`) |
| `SET DEFINE` prompt (`Enter value for ...`) | `&` character in SQL*Plus / SQL Developer | Scripts include `SET DEFINE OFF;` automatically when run as scripts |
