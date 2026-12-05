-- ============================================================================
-- 04_triggers.sql
-- Functional Oracle Triggers for Inventory Sync and Audit Logging
-- ============================================================================

-- 1. TRG_UPDATE_COPY_STATUS
-- Automatically synchronizes BOOK_COPIES.COPY_STATUS when BORROW_RECORDS are inserted or returned.
-- Respects Damaged/Lost copy conditions when returning a book.
CREATE OR REPLACE TRIGGER TRG_UPDATE_COPY_STATUS
AFTER INSERT OR UPDATE OF BORROW_STATUS, RETURN_DATE ON BORROW_RECORDS
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        IF :NEW.BORROW_STATUS IN ('Active', 'Overdue') AND :NEW.RETURN_DATE IS NULL THEN
            UPDATE BOOK_COPIES
            SET COPY_STATUS = 'Borrowed'
            WHERE COPY_ID = :NEW.COPY_ID;
        END IF;
    ELSIF UPDATING THEN
        IF :OLD.RETURN_DATE IS NULL AND (:NEW.RETURN_DATE IS NOT NULL OR :NEW.BORROW_STATUS = 'Returned') THEN
            UPDATE BOOK_COPIES
            SET COPY_STATUS = CASE
                WHEN CONDITION_STATUS IN ('Damaged', 'Lost') THEN CONDITION_STATUS
                ELSE 'Available'
            END
            WHERE COPY_ID = :NEW.COPY_ID;
        END IF;
    END IF;
END;
/

-- 2. TRG_AUDIT_BOOKS
-- Automatically logs catalogue changes (INSERT, UPDATE, DELETE) into AUDIT_LOGS
CREATE OR REPLACE TRIGGER TRG_AUDIT_BOOKS
AFTER INSERT OR UPDATE OR DELETE ON BOOKS
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        INSERT INTO AUDIT_LOGS (ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
        VALUES (
            'BOOK_CREATED',
            'BOOK',
            :NEW.BOOK_ID,
            'Created book "' || SUBSTR(:NEW.TITLE, 1, 150) || '" (ISBN: ' || :NEW.ISBN || ')'
        );
    ELSIF UPDATING THEN
        INSERT INTO AUDIT_LOGS (ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
        VALUES (
            'BOOK_UPDATED',
            'BOOK',
            :NEW.BOOK_ID,
            'Updated book "' || SUBSTR(:NEW.TITLE, 1, 150) || '" (ISBN: ' || :NEW.ISBN || ')'
        );
    ELSIF DELETING THEN
        INSERT INTO AUDIT_LOGS (ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
        VALUES (
            'BOOK_DELETED',
            'BOOK',
            :OLD.BOOK_ID,
            'Deleted book "' || SUBSTR(:OLD.TITLE, 1, 150) || '" (ISBN: ' || :OLD.ISBN || ')'
        );
    END IF;
END;
/

-- 3. TRG_AUDIT_BORROW_RECORDS
-- Automatically logs book issuance and returns in AUDIT_LOGS
CREATE OR REPLACE TRIGGER TRG_AUDIT_BORROW_RECORDS
AFTER INSERT OR UPDATE OF BORROW_STATUS, RETURN_DATE ON BORROW_RECORDS
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
        VALUES (
            :NEW.ISSUED_BY,
            :NEW.USER_ID,
            'BOOK_ISSUED',
            'BORROW_RECORD',
            :NEW.BORROW_ID,
            'Issued copy ID ' || :NEW.COPY_ID || ' to user ID ' || :NEW.USER_ID ||
            ' (Due: ' || TO_CHAR(:NEW.DUE_DATE, 'YYYY-MM-DD') || ')'
        );
    ELSIF UPDATING THEN
        IF :OLD.RETURN_DATE IS NULL AND :NEW.RETURN_DATE IS NOT NULL THEN
            INSERT INTO AUDIT_LOGS (ADMIN_ID, USER_ID, ACTION, ENTITY_TYPE, ENTITY_ID, DETAILS)
            VALUES (
                :NEW.RECEIVED_BY,
                :NEW.USER_ID,
                'BOOK_RETURNED',
                'BORROW_RECORD',
                :NEW.BORROW_ID,
                'Returned copy ID ' || :NEW.COPY_ID || ' from user ID ' || :NEW.USER_ID ||
                ' on ' || TO_CHAR(:NEW.RETURN_DATE, 'YYYY-MM-DD')
            );
        END IF;
    END IF;
END;
/
