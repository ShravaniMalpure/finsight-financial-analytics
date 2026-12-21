"""FinSight demo: read-only Streamlit app over the curated snapshot (demo_snapshot/*.csv). SYNTHETIC DATA ONLY.
Run:  streamlit run app/streamlit_app.py
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

SNAP = Path(os.environ.get("FINSIGHT_SNAPSHOT", Path(__file__).resolve().parent.parent / "demo_snapshot"))
PAGES = ["Financial Overview", "Payment Performance", "Settlement & Reconciliation", "Exception Investigation", "Merchant / Processor & Data Quality"]
KPI_DEFS = {
    "Recon rate (count)": "Matched (exact + within tolerance) / settleable transactions that are due (expected settlement date < as-of). Late settlements are NOT counted as matched.",
    "Captured (due)": "Sum of amount for settleable (SUCCESS, REFUNDED) transactions that are due. Always shown for ONE currency.",
    "Variance": "Captured (due) - de-duplicated settled gross. Components: missing + partial shortfall - over-settled + tolerance differences.",
    "Success rate": "SUCCESS + REFUNDED attempts / all attempts (PENDING counts as an attempt).",
}


@st.cache_data
def load(name: str) -> pd.DataFrame:
    return pd.read_csv(SNAP / f"{name}.csv")


def money(v: float, cur: str) -> str:
    return f"{'₹' if cur == 'INR' else '$'}{v:,.2f}"


def csv_button(df: pd.DataFrame, label: str, fname: str) -> None:
    st.download_button(label, df.to_csv(index=False).encode(), file_name=fname, mime="text/csv")


def waterfall(parts: list[tuple[str, float]], cur: str) -> alt.Chart:
    rows, run = [], 0.0
    for i, (label, v) in enumerate(parts):
        if label == "Settled gross (total)":
            rows.append({"step": label, "start": 0.0, "end": v, "order": i}); run = v
        else:
            rows.append({"step": label, "start": run, "end": run + v, "order": i}); run += v
    df = pd.DataFrame(rows)
    return alt.Chart(df).mark_bar().encode(x=alt.X("step:N", sort=alt.SortField("order"), title=None), y=alt.Y("start:Q", title=f"Amount ({cur})"), y2="end:Q",
                                           color=alt.condition(alt.datum.end >= alt.datum.start, alt.value("#2a6f97"), alt.value("#c0392b")),
                                           tooltip=["step", "start", "end"]).properties(height=320)


def main() -> None:
    st.set_page_config(page_title="FinSight (synthetic demo)", layout="wide")
    if not (SNAP / "meta.json").exists():
        st.error("Snapshot not found. Build it with `python -m finsight snapshot` (needs the local PostgreSQL pipeline) or set FINSIGHT_SNAPSHOT.")
        return
    meta = json.loads((SNAP / "meta.json").read_text())
    st.warning(meta["label"])
    st.sidebar.title("FinSight")
    page = st.sidebar.radio("Page", PAGES)
    cur = st.sidebar.selectbox("Currency (never mixed)", ["INR", "USD"])
    snap_as_of = date.fromisoformat(meta["as_of"])
    as_of = st.sidebar.date_input("As-of date (aging only)", value=snap_as_of, max_value=snap_as_of)
    st.sidebar.caption(f"Data freshness: snapshot built {meta['built_at_utc']} UTC; reconciliation as-of {meta['as_of']}; "
                       f"{meta['transactions']:,} transactions, {meta['date_range'][0]} to {meta['date_range'][1]}. Static snapshot, does not refresh.")
    with st.sidebar.expander("KPI definitions"):
        for k, v in KPI_DEFS.items():
            st.markdown(f"**{k}**: {v}")
    procs = sorted(load("recon_rate")["processor_id"].unique())
    proc = st.sidebar.multiselect("Processor", procs, default=procs)
    st.title(page)

    rr = load("recon_rate"); rr = rr[(rr.currency == cur) & rr.processor_id.isin(proc)]
    if rr.empty:
        st.info("No data for this selection."); return

    if page == PAGES[0]:
        due, matched = rr.due_txns.sum(), rr.matched_txns.sum()
        c = st.columns(4)
        c[0].metric("Due settleable txns", f"{due:,}")
        c[1].metric("Recon rate (count)", f"{100 * matched / due:.2f}%")
        c[2].metric("Captured (due)", money(rr.due_value.sum(), cur))
        c[3].metric("Matched value", money(rr.matched_value.sum(), cur))
        gs = load("gap_summary"); gs = gs[(gs.currency == cur) & gs.processor_id.isin(proc)]
        comp = gs.groupby("classification").variance.sum()
        st.subheader("Variance bridge: captured (due) to settled gross")
        steps = [("Missing", "UNMATCHED_MISSING"), ("Partial shortfall", "PARTIAL_SETTLEMENT"), ("Over-settled", "OVER_SETTLED")]
        bridge = [("Captured (due)", float(rr.due_value.sum()))] + [(n, -float(comp.get(k, 0))) for n, k in steps]
        other = float(gs[gs.classification.isin(["MATCHED_EXACT", "MATCHED_WITHIN_TOLERANCE", "LATE_SETTLEMENT", "FEE_MISMATCH", "DUPLICATE_LINE"])].variance.sum())
        bridge.append(("Tolerance/other", -other))
        settled = sum(v for _, v in bridge)
        bridge.append(("Settled gross (total)", settled))
        st.altair_chart(waterfall(bridge[:-1] + [("Settled gross (total)", settled)], cur), use_container_width=True)
        st.caption("Components are the mutually exclusive reconciliation classes (see KPI definitions). Settled gross = captured - variance components; duplicates are removed before allocation.")
        daily = load("daily_bridge"); daily = daily[daily.currency == cur]
        st.line_chart(daily.set_index("business_date")["total_variance"])
        csv_button(gs, "Download gap summary (CSV)", "gap_summary.csv")

    elif page == PAGES[1]:
        mt = load("method_trends"); mt = mt[mt.currency == cur]
        st.altair_chart(alt.Chart(mt).mark_line(point=True).encode(x="month:T", y=alt.Y("success_rate_pct:Q", scale=alt.Scale(zero=False)), color="method:N", tooltip=list(mt.columns)).properties(height=300), use_container_width=True)
        st.altair_chart(alt.Chart(mt).mark_bar().encode(x="month:T", y="captured_value:Q", color="method:N").properties(height=260), use_container_width=True)
        r7 = load("rolling_7d"); r7 = r7[r7.currency == cur]
        st.subheader("Rolling 7-day failure rate (%)"); st.line_chart(r7.set_index("business_date")["failure_rate_7d_pct"])
        fr = load("failure_reasons"); fr = fr[fr.currency == cur]
        st.subheader("Failure reasons"); st.dataframe(fr, hide_index=True)
        csv_button(mt, "Download method trends (CSV)", "method_trends.csv")

    elif page == PAGES[2]:
        gs = load("gap_summary"); gs = gs[(gs.currency == cur) & gs.processor_id.isin(proc)]
        st.dataframe(rr, hide_index=True)
        st.subheader("Classification (mutually exclusive)")
        st.dataframe(gs.groupby("classification", as_index=False)[["txns", "captured_amount", "settled_gross", "variance"]].sum(), hide_index=True)
        st.subheader("Bank reconciliation of settlement batches"); b = load("bank_recon"); st.dataframe(b[b.currency == cur], hide_index=True)
        st.subheader("Pending balances"); p = load("pending"); st.dataframe(p[(p.currency == cur) & p.processor_id.isin(proc)], hide_index=True)
        st.subheader("Time to settle (calendar days)"); st.dataframe(load("time_to_settle"), hide_index=True)

    elif page == PAGES[3]:
        ex = load("exceptions"); ex = ex[ex.currency == cur].copy()
        ex["processor_id"] = ex.processor_id.fillna("n/a")
        ex = ex[ex.processor_id.isin(proc + ["n/a"])]
        ex["due_date"] = pd.to_datetime(ex.due_date)
        ex = ex[ex.due_date.dt.date <= as_of]
        ex["age_days"] = (pd.Timestamp(as_of) - ex.due_date).dt.days
        ex["aging_bucket"] = pd.cut(ex.age_days, [-10**6, 0, 3, 7, 14, 30, 10**6], labels=["0 (not overdue)", "1-3", "4-7", "8-14", "15-30", "31+"])
        types = sorted(ex.exception_type.unique()); sel = st.multiselect("Exception type", types, default=types)
        sev = st.multiselect("Severity", ["HIGH", "MEDIUM", "LOW"], default=["HIGH", "MEDIUM", "LOW"])
        view = ex[ex.exception_type.isin(sel) & ex.severity.isin(sev)]
        if view.empty:
            st.info("No exceptions match the filters."); return
        st.metric("Open exceptions in view", f"{len(view):,}")
        st.altair_chart(alt.Chart(view.groupby(["exception_type", "aging_bucket"], observed=True).size().reset_index(name="n")).mark_bar().encode(x="aging_bucket:N", y="n:Q", color="exception_type:N"), use_container_width=True)
        top = view.reindex(view.impact_amount.abs().sort_values(ascending=False).index).head(500)
        st.subheader("Exception queue (top 500 by absolute impact; reason codes and synthetic identifiers only)")
        st.dataframe(top.drop(columns=["reason_text"]), hide_index=True)
        pick = st.selectbox("Drill through: choose an exception", top.exception_id.tolist())
        row = top[top.exception_id == pick].iloc[0]
        st.write(f"**{row.exception_type}** on {row.entity_kind} `{row.entity_id}`: {row.reason_text}. Impact {money(row.impact_amount, cur)}; due {row.due_date.date()}; age {row.age_days} days; status {row.queue_status}.")
        csv_button(view, "Download exceptions in view (CSV)", "exceptions.csv")
        st.caption("Exception flags are rule-based reconciliation breaks in synthetic data. They are not fraud findings.")

    else:
        mr = load("merchant_rank"); st.subheader("Merchants with the largest unresolved variance (min. 100 due txns)"); st.dataframe(mr[mr.currency == cur], hide_index=True)
        st.subheader("Fee agreement check"); fc = load("fee_check"); st.dataframe(fc[fc.currency == cur], hide_index=True)
        st.subheader("Disputes"); d = load("disputes"); st.dataframe(d[d.currency == cur], hide_index=True)
        st.subheader("Rule-based anomaly flags (trailing mean + 3 sd)"); a = load("anomalies"); st.dataframe(a[a.currency == cur], hide_index=True)
        st.subheader("Data quality: records quarantined or de-duplicated at load"); st.dataframe(load("data_quality"), hide_index=True)


main()
