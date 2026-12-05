-- ============================================================================
-- 05_procedures.sql
-- PL/SQL Stored Procedures for Book Issuance and Return Workflows
-- ============================================================================
SET DEFINE OFF;

-- 1. PROC_ISSUE_BOOK
-- Validates user eligibility, admin authorization, and physical copy availability
-- (with row-level locking), then creates a BORROW_RECORDS row.
CREATE OR REPLACE PROCEDURE PROC_ISSUE_BOOK (
    p_user_id         IN  NUMBER,
    p_copy_id         IN  NUMBER,
    p_admin_id        IN  NUMBER,
    p_due_date        IN  DATE,
    p_reservation_id  IN  NUMBER   DEFAULT NULL,
    p_notes           IN  VARCHAR2 DEFAULT NULL,
    p_borrow_id       OUT NUMBER
) AS
    v_user_status     USERS.ACCOUNT_STATUS%TYPE;
    v_admin_active    ADMINS.IS_ACTIVE%TYPE;
    v_copy_status     BOOK_COPIES.COPY_STATUS%TYPE;
    v_book_id         BOOK_COPIES.BOOK_ID%TYPE;
    v_active_count    NUMBER;
    v_res_user_id     RESERVATIONS.USER_ID%TYPE;
    v_res_book_id     RESERVATIONS.BOOK_ID%TYPE;
    v_res_status      RESERVATIONS.RESERVATION_STATUS%TYPE;
BEGIN
    -- Verify user exists and is active
    BEGIN
        SELECT ACCOUNT_STATUS INTO v_user_status
        FROM USERS
        WHERE USER_ID = p_user_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20001, 'User account not found.');
    END;

    IF v_user_status <> 'Active' THEN
        RAISE_APPLICATION_ERROR(-20002, 'User account is inactive and cannot borrow books.');
    END IF;

    -- Verify issuing admin exists and is active
    BEGIN
        SELECT IS_ACTIVE INTO v_admin_active
        FROM ADMINS
        WHERE ADMIN_ID = p_admin_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20003, 'Issuing administrator not found.');
    END;

    IF v_admin_active <> 1 THEN
        RAISE_APPLICATION_ERROR(-20004, 'Issuing administrator account is inactive.');
    END IF;

    -- Lock physical copy row and verify availability
    BEGIN
        SELECT COPY_STATUS, BOOK_ID INTO v_copy_status, v_book_id
        FROM BOOK_COPIES
        WHERE COPY_ID = p_copy_id
        FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20005, 'Physical book copy not found.');
    END;

    IF v_copy_status <> 'Available' THEN
        RAISE_APPLICATION_ERROR(-20006, 'Physical copy is currently not available (Status: ' || v_copy_status || ').');
    END IF;

    -- Ensure no duplicate active borrowing exists on this copy
    SELECT COUNT(*) INTO v_active_count
    FROM BORROW_RECORDS
    WHERE COPY_ID = p_copy_id
      AND RETURN_DATE IS NULL
      AND BORROW_STATUS IN ('Active', 'Overdue');

    IF v_active_count > 0 THEN
        RAISE_APPLICATION_ERROR(-20007, 'Physical copy already has an active borrowing record.');
    END IF;

    -- Validate due date is strictly after today's issue date
    IF TRUNC(p_due_date) <= TRUNC(SYSDATE) THEN
        RAISE_APPLICATION_ERROR(-20008, 'Due date must be later than today.');
    END IF;

    -- If fulfilling a reservation, validate and update it
    IF p_reservation_id IS NOT NULL THEN
        BEGIN
            SELECT USER_ID, BOOK_ID, RESERVATION_STATUS
            INTO v_res_user_id, v_res_book_id, v_res_status
            FROM RESERVATIONS
            WHERE RESERVATION_ID = p_reservation_id
            FOR UPDATE;
        EXCEPTION
            WHEN NO_DATA_FOUND THEN
                RAISE_APPLICATION_ERROR(-20009, 'Referenced reservation not found.');
        END;

        IF v_res_user_id <> p_user_id OR v_res_book_id <> v_book_id THEN
            RAISE_APPLICATION_ERROR(-20010, 'Reservation does not match the selected user or book.');
        END IF;

        IF v_res_status NOT IN ('Pending', 'Approved') THEN
            RAISE_APPLICATION_ERROR(-20011, 'Reservation is not eligible for fulfillment.');
        END IF;

        UPDATE RESERVATIONS
        SET RESERVATION_STATUS = 'Fulfilled',
            APPROVED_BY = NVL(APPROVED_BY, p_admin_id),
            FULFILLED_AT = SYSTIMESTAMP
        WHERE RESERVATION_ID = p_reservation_id;
    END IF;

    -- Insert borrowing transaction (TRG_UPDATE_COPY_STATUS sets COPY_STATUS = 'Borrowed')
    INSERT INTO BORROW_RECORDS (
        USER_ID, COPY_ID, ISSUED_BY, ISSUE_DATE, DUE_DATE, BORROW_STATUS, NOTES
    ) VALUES (
        p_user_id, p_copy_id, p_admin_id, TRUNC(SYSDATE), TRUNC(p_due_date), 'Active', p_notes
    )
    RETURNING BORROW_ID INTO p_borrow_id;
END PROC_ISSUE_BOOK;
/

-- 2. PROC_RETURN_BOOK
-- Processes return of a borrowed physical copy, invokes FN_CALCULATE_FINE,
-- records fine if overdue, and synchronizes copy availability via trigger.
CREATE OR REPLACE PROCEDURE PROC_RETURN_BOOK (
    p_borrow_id         IN  NUMBER,
    p_admin_id          IN  NUMBER,
    p_daily_rate        IN  NUMBER   DEFAULT 10,
    p_grace_days        IN  NUMBER   DEFAULT 0,
    p_condition_status  IN  VARCHAR2 DEFAULT NULL,
    p_fine_amount       OUT NUMBER
) AS
    v_copy_id           BORROW_RECORDS.COPY_ID%TYPE;
    v_due_date          BORROW_RECORDS.DUE_DATE%TYPE;
    v_issue_date        BORROW_RECORDS.ISSUE_DATE%TYPE;
    v_return_date       BORROW_RECORDS.RETURN_DATE%TYPE;
    v_borrow_status     BORROW_RECORDS.BORROW_STATUS%TYPE;
    v_admin_active      ADMINS.IS_ACTIVE%TYPE;
    v_today             DATE := TRUNC(SYSDATE);
    v_overdue_days      NUMBER;
BEGIN
    -- Verify receiving admin
    BEGIN
        SELECT IS_ACTIVE INTO v_admin_active
        FROM ADMINS
        WHERE ADMIN_ID = p_admin_id;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20012, 'Receiving administrator not found.');
    END;

    IF v_admin_active <> 1 THEN
        RAISE_APPLICATION_ERROR(-20013, 'Receiving administrator account is inactive.');
    END IF;

    -- Lock borrow record
    BEGIN
        SELECT COPY_ID, ISSUE_DATE, DUE_DATE, RETURN_DATE, BORROW_STATUS
        INTO v_copy_id, v_issue_date, v_due_date, v_return_date, v_borrow_status
        FROM BORROW_RECORDS
        WHERE BORROW_ID = p_borrow_id
        FOR UPDATE;
    EXCEPTION
        WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20014, 'Borrowing record not found.');
    END;

    IF v_return_date IS NOT NULL OR v_borrow_status = 'Returned' THEN
        RAISE_APPLICATION_ERROR(-20015, 'This borrowing record has already been returned.');
    END IF;

    IF v_today < TRUNC(v_issue_date) THEN
        RAISE_APPLICATION_ERROR(-20016, 'Return date cannot be earlier than issue date.');
    END IF;

    -- Update condition status on the copy first if specified (e.g., Damaged or Lost)
    -- so TRG_UPDATE_COPY_STATUS sets COPY_STATUS appropriately.
    IF p_condition_status IS NOT NULL THEN
        UPDATE BOOK_COPIES
        SET CONDITION_STATUS = p_condition_status
        WHERE COPY_ID = v_copy_id;
    END IF;

    -- Mark borrow record returned (trigger handles copy status sync and audit log)
    UPDATE BORROW_RECORDS
    SET RETURN_DATE = v_today,
        RECEIVED_BY = p_admin_id,
        BORROW_STATUS = 'Returned',
        RETURN_REQUESTED = 0
    WHERE BORROW_ID = p_borrow_id;

    -- Calculate applicable overdue fine using stored function
    p_fine_amount := FN_CALCULATE_FINE(v_due_date, v_today, p_daily_rate, p_grace_days);

    IF p_fine_amount > 0 THEN
        v_overdue_days := GREATEST(0, v_today - TRUNC(v_due_date));
        INSERT INTO FINES (BORROW_ID, AMOUNT, REASON, FINE_STATUS)
        VALUES (
            p_borrow_id,
            p_fine_amount,
            'Overdue return by ' || v_overdue_days || ' day(s)',
            'Unpaid'
        );
    END IF;
END PROC_RETURN_BOOK;
/
