-- Show every bucket, including buckets with no appointments.
WITH buckets (bucket_id, lead_time_bucket) AS (
    VALUES (1, '0-3 days'), (2, '4-7 days'), (3, '8-14 days'), (4, '15+ days')
),
lead_times AS (
    SELECT status, JULIANDAY(appointment_on) - JULIANDAY(booked_on) AS lead_days
    FROM appointments
),
classified AS (
    SELECT
        status,
        CASE
            WHEN lead_days <= 3 THEN 1
            WHEN lead_days <= 7 THEN 2
            WHEN lead_days <= 14 THEN 3
            ELSE 4
        END AS bucket_id
    FROM lead_times
),
outcomes AS (
    SELECT
        buckets.bucket_id,
        buckets.lead_time_bucket,
        COUNT(classified.status) AS appointments,
        COUNT(CASE WHEN classified.status = 'attended' THEN 1 END) AS attended,
        COUNT(CASE WHEN classified.status = 'no_show' THEN 1 END) AS no_show,
        COUNT(CASE WHEN classified.status = 'cancelled' THEN 1 END) AS cancelled,
        COUNT(CASE WHEN classified.status IN ('attended', 'no_show') THEN 1 END) AS eligible_appointments
    FROM buckets
    LEFT JOIN classified ON buckets.bucket_id = classified.bucket_id
    GROUP BY buckets.bucket_id, buckets.lead_time_bucket
)
SELECT
    lead_time_bucket, appointments, attended, no_show, cancelled, eligible_appointments,
    ROUND(100.0 * no_show / NULLIF(eligible_appointments, 0), 2) AS no_show_rate_pct
FROM outcomes
ORDER BY bucket_id;
