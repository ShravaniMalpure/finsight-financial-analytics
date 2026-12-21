# PLAN - FinSight reconciliation workbench

Goal: an explainable, tested reconciliation analytics project for a **fictional** payment processor (synthetic data). SQL + Python is the product; Streamlit is the recruiter demo; Power BI is a spec for the owner to build.

## Milestones and acceptance
1. Skeleton, schema (raw/quarantine/analytics), plan, docs. *Done when migrations apply on an empty database.*
2. Deterministic generator (>= 120k transactions, 12-18 months, injected faults), loader, validation/quarantine. *Done when standard dataset loads idempotently.*
3. Reconciliation SQL (`run_reconciliation`): line, transaction, refund, batch, bank, exception queue. *Done when classes are exclusive and the bridge conserves.*
4. 18 analytics questions + runner writing real outputs.
5. Fixture with hand-calculated expectations; tests for exact/partial/multi-line/refund/duplicate/missing/orphan/fee/tolerance/currency/business-day/idempotency.
6. Snapshot + Power BI export + Streamlit demo (5 pages) + smoke test.
7. Benchmarks (EXPLAIN, index, 3x scale), CI file, README, business brief, handover.

## Decisions
- PostgreSQL 16 + psycopg 3 (no ORM: the SQL is the point). Python only for generation, loading, runners.
- Reconciliation in plpgsql so the same logic is testable in SQL and reusable by any front end.
- Streamlit over a CSV snapshot, so the public demo needs no database/credentials.
- Power BI: specs and typed export only; Claude cannot author or publish a .pbix.
- Out of scope: real data, payments, fraud scoring, Kubernetes, paid services.

## Prerequisites (owner)
Python 3.11-3.13, PostgreSQL 16 (or Docker), Power BI Desktop (Windows) for the report, a GitHub account only if you choose to publish.
