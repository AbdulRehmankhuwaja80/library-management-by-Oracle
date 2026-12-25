-- Circulation uses the same reservation-then-copy lock order as hold management.
SET DEFINE OFF;
CREATE OR REPLACE PROCEDURE PROC_ISSUE_BOOK (
    p_user_id IN NUMBER, p_copy_id IN NUMBER, p_admin_id IN NUMBER,
    p_due_date IN DATE, p_reservation_id IN NUMBER DEFAULT NULL,
    p_notes IN VARCHAR2 DEFAULT NULL, p_borrow_id OUT NUMBER
) AS
    v_count NUMBER;
    v_book_id NUMBER;
    v_status VARCHAR2(20);
    v_res_id NUMBER := p_reservation_id;
    v_res_user NUMBER;
    v_res_book NUMBER;
    v_res_status VARCHAR2(20);
    v_held_copy NUMBER;
    v_expires TIMESTAMP;
BEGIN
    SELECT COUNT(*) INTO v_count FROM USERS WHERE USER_ID = p_user_id AND ACCOUNT_STATUS = 'Active';
    IF v_count = 0 THEN RAISE_APPLICATION_ERROR(-20002, 'An active member account is required.'); END IF;
    SELECT COUNT(*) INTO v_count FROM ADMINS WHERE ADMIN_ID = p_admin_id AND IS_ACTIVE = 1;
    IF v_count = 0 THEN RAISE_APPLICATION_ERROR(-20004, 'An active staff account is required.'); END IF;
    IF p_due_date IS NULL OR TRUNC(p_due_date) <= TRUNC(SYSDATE) THEN
        RAISE_APPLICATION_ERROR(-20008, 'Due date must be later than today.');
    END IF;
    BEGIN
        SELECT BOOK_ID INTO v_book_id FROM BOOK_COPIES WHERE COPY_ID = p_copy_id;
    EXCEPTION WHEN NO_DATA_FOUND THEN
        RAISE_APPLICATION_ERROR(-20005, 'Physical book copy not found.');
    END;
    IF v_res_id IS NULL THEN
        BEGIN
            SELECT RESERVATION_ID INTO v_res_id FROM (
                SELECT RESERVATION_ID FROM RESERVATIONS
                WHERE USER_ID = p_user_id AND BOOK_ID = v_book_id
                  AND (RESERVATION_STATUS IN ('Pending', 'Approved')
                       OR (RESERVATION_STATUS = 'Ready' AND HELD_COPY_ID = p_copy_id))
                ORDER BY CASE WHEN RESERVATION_STATUS = 'Ready' THEN 0 ELSE 1 END, RESERVATION_DATE
            ) WHERE ROWNUM = 1;
        EXCEPTION WHEN NO_DATA_FOUND THEN NULL;
        END;
    END IF;
    IF v_res_id IS NOT NULL THEN
        BEGIN
            SELECT USER_ID, BOOK_ID, RESERVATION_STATUS, HELD_COPY_ID, HOLD_EXPIRES_AT
            INTO v_res_user, v_res_book, v_res_status, v_held_copy, v_expires
            FROM RESERVATIONS WHERE RESERVATION_ID = v_res_id FOR UPDATE;
        EXCEPTION WHEN NO_DATA_FOUND THEN
            RAISE_APPLICATION_ERROR(-20009, 'Referenced reservation not found.');
        END;
        IF v_res_user <> p_user_id OR v_res_book <> v_book_id THEN
            RAISE_APPLICATION_ERROR(-20010, 'Reservation does not match the selected member or book.');
        END IF;
        IF v_res_status NOT IN ('Pending', 'Approved', 'Ready') THEN
            RAISE_APPLICATION_ERROR(-20011, 'This reservation cannot be issued. Refresh the page.');
        END IF;
        IF v_res_status = 'Ready' AND (v_held_copy <> p_copy_id OR v_expires <= LOCALTIMESTAMP) THEN
            RAISE_APPLICATION_ERROR(-20017, 'Select the held copy before its collection deadline.');
        END IF;
    END IF;
    SELECT COPY_STATUS INTO v_status FROM BOOK_COPIES WHERE COPY_ID = p_copy_id FOR UPDATE;
    IF v_status <> 'Available' AND NOT (
        v_status = 'Reserved' AND NVL(v_res_status, '-') = 'Ready' AND v_held_copy = p_copy_id
    ) THEN
        RAISE_APPLICATION_ERROR(-20006, 'This copy is unavailable or held for another member.');
    END IF;
    SELECT COUNT(*) INTO v_count FROM BORROW_RECORDS
    WHERE COPY_ID = p_copy_id AND RETURN_DATE IS NULL AND BORROW_STATUS IN ('Active', 'Overdue');
    IF v_count > 0 THEN RAISE_APPLICATION_ERROR(-20007, 'This copy is already borrowed.'); END IF;
    INSERT INTO BORROW_RECORDS (USER_ID, COPY_ID, ISSUED_BY, ISSUE_DATE, DUE_DATE, BORROW_STATUS, NOTES)
    VALUES (p_user_id, p_copy_id, p_admin_id, TRUNC(SYSDATE), TRUNC(p_due_date), 'Active', p_notes)
    RETURNING BORROW_ID INTO p_borrow_id;
    IF v_res_id IS NOT NULL THEN
        UPDATE RESERVATIONS SET RESERVATION_STATUS = 'Fulfilled', BORROW_ID = p_borrow_id,
            APPROVED_BY = NVL(APPROVED_BY, p_admin_id), FULFILLED_AT = LOCALTIMESTAMP
        WHERE RESERVATION_ID = v_res_id;
    END IF;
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
