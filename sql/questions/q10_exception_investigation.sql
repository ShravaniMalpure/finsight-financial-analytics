-- Q10 Exception investigation record for ONE exception (parameter %(exception_id)s). Grain: one row per related record (kind).
SELECT 'EXCEPTION' AS kind, e.exception_id AS ref, e.exception_type AS detail, e.impact_amount AS amount, e.reason_text AS note FROM analytics.exception e WHERE e.exception_id = %(exception_id)s
UNION ALL SELECT 'TRANSACTION', p.txn_id, p.status || ' / ' || p.method, p.amount, 'expected settlement ' || p.expected_settlement_date
  FROM analytics.exception e JOIN analytics.fact_payment p ON p.txn_id = e.entity_id WHERE e.exception_id = %(exception_id)s AND e.entity_kind = 'TRANSACTION'
UNION ALL SELECT 'SETTLEMENT_LINE', l.line_id, l.line_type || ' batch ' || l.batch_id, l.gross_amount, 'fee ' || l.fee_amount || ' on ' || l.settlement_date || ' [' || rl.line_class || ']'
  FROM analytics.exception e JOIN analytics.fact_settlement_line l ON l.txn_id = e.entity_id OR l.line_id = e.entity_id JOIN analytics.recon_line rl USING (line_id) WHERE e.exception_id = %(exception_id)s
UNION ALL SELECT 'REFUND', r.refund_id, r.refund_type, r.amount, 'expected settlement ' || r.expected_settlement_date
  FROM analytics.exception e JOIN analytics.fact_refund r ON r.txn_id = e.entity_id OR r.refund_id = e.entity_id WHERE e.exception_id = %(exception_id)s
ORDER BY 1, 2;
