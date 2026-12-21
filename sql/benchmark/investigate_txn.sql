-- Benchmark query: all settlement lines for one transaction (the drill-through access path).
SELECT l.* FROM analytics.fact_settlement_line l WHERE l.txn_id = %(txn_id)s;
