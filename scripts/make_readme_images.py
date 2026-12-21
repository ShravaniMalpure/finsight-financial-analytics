"""Build README images for FinSight from the committed demo_snapshot CSVs. Usage: python scripts/make_readme_images.py"""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SNAP, IMG = ROOT / "demo_snapshot", ROOT / "docs" / "images"
IMG.mkdir(parents=True, exist_ok=True)
BLUE, ORANGE, GREY = "#2a6fb0", "#d9792b", "#8a8f98"

def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", alpha=.25)

# 1 classification of due/settleable transactions
g = pd.read_csv(SNAP / "gap_summary.csv").groupby("classification").txns.sum().sort_values()
fig, ax = plt.subplots(figsize=(9, 4.2))
ax.barh(g.index, g.values, color=[BLUE if c.startswith("MATCHED") else ORANGE for c in g.index])
ax.set_xscale("log")
for i, v in enumerate(g.values):
    ax.text(v * 1.08, i, f"{v:,}", va="center", fontsize=8)
ax.set_xlabel("Transactions (log scale)"); ax.set_title("Reconciliation outcome per transaction (blue = matched)"); style(ax)
fig.tight_layout(); fig.savefig(IMG / "reconciliation_outcomes.png", dpi=130); plt.close(fig)

# 2 recon rate by processor/currency
r = pd.read_csv(SNAP / "recon_rate.csv")
lab = r.processor_id + " " + r.currency
fig, ax = plt.subplots(figsize=(9, 3.6))
ax.bar(lab, r.recon_rate_count_pct, color=[BLUE if c == "INR" else ORANGE for c in r.currency])
ax.set_ylim(90, 100); ax.set_ylabel("Reconciliation rate % (by count)")
for i, v in enumerate(r.recon_rate_count_pct):
    ax.text(i, v + .1, f"{v:.1f}", ha="center", fontsize=8)
ax.set_title("Reconciliation rate by processor and currency"); ax.grid(axis="y", alpha=.25)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(IMG / "recon_rate_by_processor.png", dpi=130); plt.close(fig)

# 3 daily INR variance
d = pd.read_csv(ROOT / "reports" / "outputs" / "q01_daily_financial_bridge.csv", parse_dates=["business_date"])
d = d[d.currency == "INR"]
fig, ax = plt.subplots(figsize=(9, 3.6))
ax.plot(d.business_date, d.total_variance / 1e3, color=BLUE, lw=1)
ax.set_ylabel("Variance (INR thousand)"); ax.set_title("Daily settlement variance, INR (captured minus settled)")
ax.grid(axis="y", alpha=.25)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(IMG / "daily_variance_inr.png", dpi=130); plt.close(fig)

# 4 method success rate
m = pd.read_csv(SNAP / "method_trends.csv", parse_dates=["month"]); m = m[m.currency == "INR"]
fig, ax = plt.subplots(figsize=(9, 3.6))
for meth, grp in m.groupby("method"):
    ax.plot(grp.month, grp.success_rate_pct, marker="o", ms=3, label=meth)
ax.set_ylabel("Success rate %"); ax.legend(frameon=False, ncol=4); ax.set_title("Payment success rate by method, INR")
ax.grid(axis="y", alpha=.25)
for s in ("top", "right"): ax.spines[s].set_visible(False)
fig.tight_layout(); fig.savefig(IMG / "method_success_rate.png", dpi=130); plt.close(fig)
