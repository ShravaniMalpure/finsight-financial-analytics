"""DAX measures (docs/powerbi/measures.dax) must match tested SQL. DAX itself cannot run here, so each measure's logic is re-implemented in pandas
over the exported CSVs and compared with the SQL outputs (q11, q03). If you change a DAX measure, change the mirror below and re-run."""
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
EXP, OUT = ROOT / "powerbi_export", ROOT / "reports" / "outputs"


@pytest.mark.skipif(not (EXP / "fact_payment.csv").exists() or not (OUT / "q11_reconciliation_rate.csv").exists(), reason="export/outputs not built")
def test_dax_mirror_matches_sql():
    fp = pd.read_csv(EXP / "fact_payment.csv")
    sql = pd.read_csv(OUT / "q11_reconciliation_rate.csv")
    due = fp[fp.is_due]
    matched = due[due.classification.isin(["MATCHED_EXACT", "MATCHED_WITHIN_TOLERANCE"])]
    got = pd.DataFrame({"due": due.groupby(["processor_id", "currency"]).size(), "matched": matched.groupby(["processor_id", "currency"]).size(),
                        "due_value": due.groupby(["processor_id", "currency"]).amount.sum()}).reset_index()
    got["rate"] = (100 * got.matched / got.due).round(2)
    m = sql.merge(got, on=["processor_id", "currency"])
    assert len(m) == len(sql) == len(got)
    assert (m.due_txns == m.due).all() and (m.matched_txns == m.matched).all()
    assert (m.recon_rate_count_pct - m.rate).abs().max() < 0.005
    assert (m.due_value_x - m.due_value_y).abs().max() < 0.01
    gap = pd.read_csv(OUT / "q03_settlement_gap_summary.csv")
    var_sql = gap[gap.classification == "PARTIAL_SETTLEMENT"].variance.sum()
    assert abs(fp[fp.classification == "PARTIAL_SETTLEMENT"].variance_amount.sum() - var_sql) < 0.01
