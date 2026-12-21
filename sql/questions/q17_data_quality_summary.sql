-- Q17 Data-quality summary: records quarantined or de-duplicated at load. Grain: source table x reason.
SELECT source_table, reason_code, action, count(*) AS records FROM quarantine.rejected_record GROUP BY 1, 2, 3 ORDER BY 1, records DESC;
