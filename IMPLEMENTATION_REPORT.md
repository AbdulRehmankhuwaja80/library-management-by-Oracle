# Library usability implementation report

## Single entry point

- `/` now presents Member Login, Create Account, and Admin Login.
- All authentication screens link back to library home; signing out returns there.
- Signed-in visitors get a Continue to my dashboard shortcut.
- Public pages start without Oracle credentials. Database operations still use Oracle exclusively and return a friendly 503 screen if setup/connectivity is missing.

## Member experience

- A prominent dashboard search and actionable library updates put collection deadlines, upcoming due dates, overdue books, requested returns, and completed returns in view.
- One catalogue handles title/author/ISBN search, category, availability, and year filters. Existing search URLs use the same screen.
- Book cards have locally rendered typographic cover artwork, availability labels, and a clear request/waitlist action. Existing requests show Track request instead of another reservation button.
- Details put the borrowing period, shelf location, and request action together.
- Reservations show Requested → Approved → Ready → Borrowed → Returned, with next-step guidance, collection deadlines, and a waiting-list position for pending/approved requests.
- Members can cancel any active request; cancelling a ready request releases its copy.
- Return guidance explains that a loan stays open until staff physically receive the copy.
- Fines separate live estimates from assessed fines, show the charge policy and outstanding balance, and include payment receipts/history.
- Phone layouts add a bottom navigation bar and labelled loan/fine cards in place of wide tables.
- Focus indicators, a skip link, input labels, persistent messages, reduced-motion styling, and text status labels improve accessibility. A formal accessibility audit has not been performed.

## Staff workflows and permissions

- Paged member/book/copy search replaces the former 500-title dropdown limit. Catalogue management has pagination with filters preserved.
- Circulation accepts accession numbers from a keyboard-style barcode scanner or typed search. Camera barcode decoding is not included.
- Opening Issue held copy prefills the member and held copy. Matching reservations are linked by the stored procedure, without entering an ID manually.
- Approval allocates an actual physical copy when available. If stock is unavailable, the request remains Approved and staff use Prepare a copy when stock returns.
- Collection holds last 3 days. Expired copies are released on the next relevant web request; there is no background scheduler. Staff review order remains manual; the displayed waiting position is informational.
- Assistants can handle circulation, requests, and payments. Librarians can also manage the catalogue, inventory, members, reports, and fine waivers. Superadmins additionally access the audit log.
- Staff role and account status are refreshed from Oracle for authenticated requests. Disabled members/staff lose access on their next protected request.
- Inventory changes cannot manually release a held copy or bypass the circulation workflow for a borrowed copy.

## Database and correctness changes

- Reservations add `HELD_COPY_ID`, `READY_AT`, `HOLD_EXPIRES_AT`, and `BORROW_ID`.
- New Ready/Expired reservation states and Reserved copy status support collection holds.
- Constraints prevent multiple ready reservations for one copy and incomplete Ready records.
- Issue processing validates ownership, held-copy identity, and collection deadline under row locks. Issuing the copy links the resulting loan to the request.
- Fine summaries subtract partial payments; total paid includes partial receipts; a waiver applies only to the remaining unpaid portion. Waived fines display a zero collectible balance.
- Dashboard totals and fine report CSV output use the corrected balances.
- Database errors no longer expose raw internal details to members. CSRF protection remains enabled; quick-reserve redirects are restricted to local paths.
- Existing fulfilled reservations cannot always be linked retrospectively to a loan, because the old schema did not store that relationship. Complete request-to-return tracking applies to newly linked loans; older borrowing history is retained.

## Setup and validation

1. Dependencies are installed in the local `.venv`.
2. Copy `.env.example` to `.env` and set your Oracle application credentials and Flask secret key. Restart after changing configuration.
3. Existing schema: run `database/08_usability_upgrade.sql` with SQL Developer Run Script (F5) or SQL*Plus. Fresh schema: run the updated `01..07` scripts. Oracle DDL commits implicitly; use your normal schema backup process before upgrades.
4. Run `scripts/test_connection.py` and `scripts/validate_database.py` using the virtual environment's Python.
5. Start with `.\.venv\Scripts\python.exe run.py` and open http://127.0.0.1:5000/.

Validation completed locally:

- 65 application/business-rule tests passed.
- 7 Oracle integration tests were skipped because no `.env` or Oracle credentials were provided. These include existing PL/SQL workflows plus collection-hold ownership, cancellation/expiry, automatic loan linkage, partial payments, and partial waiver regression coverage.
- Python source and Jinja templates compile; JavaScript syntax was checked.
- Desktop landing/catalogue and mobile requests/loans/circulation were inspected in a browser using explicitly labelled sample data. The sample preview was removed afterward.

The Oracle service is installed/running on this machine, but the schema upgrade and
live database workflows have **not** been executed or verified. No existing Oracle
data was changed. The local URL is for this computer; no public hosting or domain
has been configured. In-app updates are live status reminders, not email/SMS or a
persistent read/unread notification inbox.
