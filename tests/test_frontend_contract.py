from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / "app" / "static" / "index.html").read_text(encoding="utf-8")
JAVASCRIPT = (ROOT / "app" / "static" / "app.js").read_text(encoding="utf-8")


def test_static_receipt_does_not_claim_solver_outputs() -> None:
    receipt = HTML.split('<article class="receipt"', 1)[1].split("</article>", 1)[0]
    assert "₹8,287" not in receipt
    assert "₹1,729" not in receipt
    assert "Chintamani APMC" not in receipt
    assert "Waiting for the solver" in receipt


def test_accessible_fallbacks_and_judge_controls_exist() -> None:
    assert "<noscript>" in HTML
    assert 'id="language-select"' in HTML
    for control in ("pause", "restart", "skip", "prev", "next", "close"):
        assert f'id="judge-{control}"' in HTML


def test_language_and_timed_demo_contract() -> None:
    assert re.search(r"\bhi:\s*\{", JAVASCRIPT)
    assert re.search(r"\bkn:\s*\{", JAVASCRIPT)
    match = re.search(r"const judgeDurations = \[([^]]+)]", JAVASCRIPT)
    assert match is not None
    durations = [int(value.strip()) for value in match.group(1).split(",")]
    assert len(durations) == 7
    assert sum(durations) == 30
    assert "prefers-reduced-motion: reduce" in JAVASCRIPT
