-- Group by the month the appointment was scheduled to take place.
WITH outcomes AS (
    SELECT
        SUBSTR(appointment_on, 1, 7) AS month,
        clinic,
        COUNT(*) AS appointments,
        COUNT(CASE WHEN status = 'attended' THEN 1 END) AS attended,
        COUNT(CASE WHEN status = 'no_show' THEN 1 END) AS no_show,
        COUNT(CASE WHEN status = 'cancelled' THEN 1 END) AS cancelled,
        COUNT(CASE WHEN status IN ('attended', 'no_show') THEN 1 END) AS eligible_appointments
    FROM appointments
    GROUP BY SUBSTR(appointment_on, 1, 7), clinic
)
SELECT
    month, clinic, appointments, attended, no_show, cancelled, eligible_appointments,
    ROUND(100.0 * no_show / NULLIF(eligible_appointments, 0), 2) AS no_show_rate_pct
FROM outcomes
ORDER BY month, clinic;
