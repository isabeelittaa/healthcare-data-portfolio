-- Keep cancelled appointments in volume while excluding them from the rate.
WITH outcomes AS (
    SELECT
        specialty,
        COUNT(*) AS appointments,
        COUNT(CASE WHEN status = 'attended' THEN 1 END) AS attended,
        COUNT(CASE WHEN status = 'no_show' THEN 1 END) AS no_show,
        COUNT(CASE WHEN status = 'cancelled' THEN 1 END) AS cancelled,
        COUNT(CASE WHEN status IN ('attended', 'no_show') THEN 1 END) AS eligible_appointments
    FROM appointments
    GROUP BY specialty
)
SELECT
    specialty, appointments, attended, no_show, cancelled, eligible_appointments,
    ROUND(100.0 * no_show / NULLIF(eligible_appointments, 0), 2) AS no_show_rate_pct
FROM outcomes
ORDER BY specialty;
