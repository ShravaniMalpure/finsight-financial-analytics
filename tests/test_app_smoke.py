"""Dashboard smoke test: every page renders against the demo snapshot without exceptions (needs `python -m finsight snapshot` first)."""
from pathlib import Path

import pytest

SNAP = Path(__file__).resolve().parent.parent / "demo_snapshot"
APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")
PAGES = ["Financial Overview", "Payment Performance", "Settlement & Reconciliation", "Exception Investigation", "Merchant / Processor & Data Quality"]


@pytest.mark.skipif(not (SNAP / "meta.json").exists(), reason="demo snapshot not built")
@pytest.mark.parametrize("page", PAGES)
@pytest.mark.parametrize("cur", ["INR", "USD"])
def test_page_renders(page, cur):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    at.sidebar.radio[0].set_value(page).run()
    at.sidebar.selectbox[0].set_value(cur).run()
    assert not at.exception, at.exception
    assert any("SYNTHETIC" in w.value for w in at.warning)
