"""Quantitative editorial & safety evaluation suite for DispatchOS editions."""

from __future__ import annotations

import re
from typing import Any

from app.models.schemas import EditionDetail


def _clamp_tweet(text: str, limit: int = 280) -> str:
    clean = re.sub(r"\s+", " ", (text or "")).strip()
    if len(clean) <= limit:
        return clean
    return clean[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"


def evaluate_edition(edition: EditionDetail) -> dict[str, Any]:
    """Run deterministic quality, grounding, formatting, and X-readiness evals on an edition."""
    checks: list[dict[str, Any]] = []
    source_ids = {s.id for s in edition.sources}
    max_sid = max(source_ids) if source_ids else 0

    # 1. Valid Inline Citation Coverage
    cited_nums = [int(m) for m in re.findall(r"\[(\d+)\]", edition.final_markdown)]
    invalid_cites = [n for n in cited_nums if n < 1 or n > max_sid]
    cite_score = 100 if (cited_nums and not invalid_cites) else (50 if not invalid_cites else 20)
    checks.append({
        "id": "citation_integrity",
        "name": "Citation Integrity",
        "passed": bool(cited_nums) and not invalid_cites,
        "score": cite_score,
        "detail": (
            f"{len(set(cited_nums))} unique inline citations; {len(invalid_cites)} broken refs."
        ),
    })

    # 2. Claim Grounding Rate
    claims = edition.claims
    if claims:
        grounded = [
            c
            for c in claims
            if c.source_ids and all(sid in source_ids for sid in c.source_ids) and c.confidence >= 60
        ]
        ground_score = round((len(grounded) / len(claims)) * 100)
    else:
        ground_score = 0
    checks.append({
        "id": "claim_grounding",
        "name": "Claim Grounding",
        "passed": ground_score >= 80,
        "score": ground_score,
        "detail": f"{ground_score}% of {len(claims)} claims map to verified source IDs (>=60% conf).",
    })

    # 3. Source Diversity & Real Publisher Attribution
    domains = [s.domain for s in edition.sources]
    unique_domains = len(set(domains))
    wrapper_hits = sum(1 for d in domains if "news.google.com" in d.lower())
    div_ratio = unique_domains / max(1, len(domains))
    div_score = max(0, min(100, round(div_ratio * 100) - wrapper_hits * 12))
    checks.append({
        "id": "source_diversity",
        "name": "Source Diversity",
        "passed": wrapper_hits == 0 and (div_ratio >= 0.6 or len(domains) <= 2),
        "score": div_score,
        "detail": (
            f"{unique_domains}/{len(domains)} unique domains; "
            f"{wrapper_hits} wrapper (news.google.com) domain(s)."
        ),
    })

    # 4. Non-Duplicate Prose Check
    body_lines = [
        line.strip().lower()
        for line in edition.final_markdown.splitlines()
        if len(line.strip()) > 35 and not line.strip().startswith(("#", "---", "- ["))
    ]
    unique_lines = len(set(body_lines))
    dup_count = len(body_lines) - unique_lines
    sub_norm = edition.subtitle.strip().lower()
    dup_sub_in_body = sum(1 for ln in body_lines if ln.strip("* ") == sub_norm and len(sub_norm) > 20)
    dup_score = 100 if (dup_count == 0 and dup_sub_in_body == 0) else max(40, 100 - (dup_count + dup_sub_in_body) * 20)
    checks.append({
        "id": "prose_uniqueness",
        "name": "No Duplicate Prose",
        "passed": dup_count == 0 and dup_sub_in_body == 0,
        "score": dup_score,
        "detail": f"{dup_count} duplicate paragraph(s), {dup_sub_in_body} repeated subtitle line(s).",
    })

    # 5. X Thread 280-Char Compliance
    thread = edition.social_kit.x_thread
    over_limit = [i + 1 for i, t in enumerate(thread) if len(t) > 280]
    x_score = 100 if (thread and not over_limit) else (0 if not thread else max(25, 100 - len(over_limit) * 25))
    checks.append({
        "id": "x_thread_compliance",
        "name": "X Thread <= 280 Chars",
        "passed": bool(thread) and not over_limit,
        "score": x_score,
        "detail": (
            f"{len(thread)} post(s); {len(over_limit)} over 280 chars"
            + (f" (posts {over_limit})." if over_limit else " — ready to post.")
        ),
    })

    # 6. Sentiment Normalization
    sent = edition.sentiment
    sent_sum = sent.positive_pct + sent.neutral_pct + sent.negative_pct
    checks.append({
        "id": "sentiment_normalized",
        "name": "Sentiment Normalized",
        "passed": sent_sum == 100 and -1.0 <= sent.score <= 1.0,
        "score": 100 if sent_sum == 100 else 50,
        "detail": f"Distribution sums to {sent_sum}% (polarity {sent.score:+.2f}).",
    })

    # 7. Readability Band
    grade = edition.metrics.readability_grade
    read_ok = 6.0 <= grade <= 15.5
    checks.append({
        "id": "readability_band",
        "name": "Readability Band",
        "passed": read_ok,
        "score": 100 if read_ok else 65,
        "detail": f"Flesch-Kincaid grade {grade} (target 6.0–15.5).",
    })

    # 8. Dual-Voice Audio Script Ready
    speakers = {line.speaker for line in edition.podcast_script}
    audio_ok = len(edition.podcast_script) >= 2 and len(speakers) >= 2
    checks.append({
        "id": "audio_script_ready",
        "name": "Audio Script Ready",
        "passed": audio_ok,
        "score": 100 if audio_ok else 50,
        "detail": f"{len(edition.podcast_script)} lines across {len(speakers)} host voice(s).",
    })

    overall = round(sum(c["score"] for c in checks) / len(checks)) if checks else 0
    passed_count = sum(1 for c in checks if c["passed"])
    if overall >= 95:
        letter = "A+"
    elif overall >= 90:
        letter = "A"
    elif overall >= 82:
        letter = "B+"
    elif overall >= 75:
        letter = "B"
    else:
        letter = "C"

    return {
        "edition_id": edition.id,
        "title": edition.title,
        "overall_score": overall,
        "grade": letter,
        "passed": passed_count,
        "total": len(checks),
        "checks": checks,
    }


def evaluate_all_editions(editions: list[EditionDetail]) -> dict[str, Any]:
    """Run evals across all saved editions and return an aggregate newsroom scorecard."""
    results = [evaluate_edition(ed) for ed in editions]
    if not results:
        return {
            "editions_evaluated": 0,
            "average_score": 0,
            "pass_rate_pct": 0,
            "grade": "—",
            "check_averages": [],
            "editions": [],
        }

    avg_score = round(sum(r["overall_score"] for r in results) / len(results), 1)
    total_checks = sum(r["total"] for r in results)
    total_passed = sum(r["passed"] for r in results)
    pass_rate = round((total_passed / max(1, total_checks)) * 100, 1)

    bucket: dict[str, list[dict[str, Any]]] = {}
    for res in results:
        for chk in res["checks"]:
            bucket.setdefault(chk["id"], []).append(chk)

    check_averages = [
        {
            "id": cid,
            "name": items[0]["name"],
            "avg_score": round(sum(i["score"] for i in items) / len(items), 1),
            "pass_count": sum(1 for i in items if i["passed"]),
            "total": len(items),
        }
        for cid, items in bucket.items()
    ]

    if avg_score >= 95:
        grade = "A+"
    elif avg_score >= 90:
        grade = "A"
    elif avg_score >= 82:
        grade = "B+"
    elif avg_score >= 75:
        grade = "B"
    else:
        grade = "C"

    return {
        "editions_evaluated": len(results),
        "average_score": avg_score,
        "pass_rate_pct": pass_rate,
        "grade": grade,
        "check_averages": check_averages,
        "editions": results,
    }


def sanitize_x_thread(posts: list[str], limit: int = 280) -> list[str]:
    """Ensure every X post strictly stays within X's 280-character limit."""
    return [_clamp_tweet(p, limit) for p in posts if (p or "").strip()]
