"""Automated editorial evaluation tests covering DispatchOS quality invariants."""

from __future__ import annotations

from app.db.database import NewsroomDB
from app.services.evals import evaluate_all_editions, evaluate_edition, sanitize_x_thread
from app.services.seed import seed_initial_data


def test_sanitize_x_thread_enforces_280_limit() -> None:
    long_post = "A" * 10 + " " + " ".join(["breakthrough"] * 40)
    clamped = sanitize_x_thread([long_post, "Short crisp post"], limit=280)
    assert len(clamped) == 2
    assert len(clamped[0]) <= 280
    assert clamped[0].endswith("…")
    assert clamped[1] == "Short crisp post"


def test_seeded_showcase_edition_passes_evals(tmp_path) -> None:
    db = NewsroomDB(str(tmp_path / "eval_test.db"))
    seed_initial_data(db)
    ed = db.get_edition("ed_welcome_brief")
    assert ed is not None

    report = evaluate_edition(ed)
    assert report["overall_score"] >= 90
    assert report["grade"] in {"A+", "A"}
    assert report["passed"] == report["total"]

    suite = evaluate_all_editions([ed])
    assert suite["editions_evaluated"] == 1
    assert suite["pass_rate_pct"] == 100.0
    assert len(suite["check_averages"]) == 8
