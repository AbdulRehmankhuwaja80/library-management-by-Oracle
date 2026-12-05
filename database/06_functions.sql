-- ============================================================================
-- 06_functions.sql
-- PL/SQL Stored Functions for Fine Calculation
-- ============================================================================
SET DEFINE OFF;

-- FN_CALCULATE_FINE
-- Computes overdue fine from due date, return date, daily rate, and grace days.
CREATE OR REPLACE FUNCTION FN_CALCULATE_FINE (
    p_due_date     IN DATE,
    p_return_date  IN DATE   DEFAULT SYSDATE,
    p_daily_rate   IN NUMBER DEFAULT 10,
    p_grace_days   IN NUMBER DEFAULT 0
) RETURN NUMBER AS
    v_effective_return DATE;
    v_overdue_days     NUMBER;
    v_billable_days    NUMBER;
BEGIN
    IF p_due_date IS NULL THEN
        RETURN 0;
    END IF;

    v_effective_return := TRUNC(NVL(p_return_date, SYSDATE));
    v_overdue_days := v_effective_return - TRUNC(p_due_date);

    IF v_overdue_days <= NVL(p_grace_days, 0) THEN
        RETURN 0;
    END IF;

    v_billable_days := v_overdue_days - NVL(p_grace_days, 0);
    RETURN ROUND(v_billable_days * GREATEST(NVL(p_daily_rate, 10), 0), 2);
END FN_CALCULATE_FINE;
/

-- Recompile PROC_RETURN_BOOK now that FN_CALCULATE_FINE exists
ALTER PROCEDURE PROC_RETURN_BOOK COMPILE;
