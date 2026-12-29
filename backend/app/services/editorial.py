"""Editorial NLP & publishing utilities: readability, sentiment, diffing, HTML export."""

from __future__ import annotations

import difflib
import html
import re
from collections import Counter

from app.models.schemas import (
    DiffResponse,
    DiffSegment,
    EditionDetail,
    MetricCallout,
    SentimentBreakdown,
)

POSITIVE_WORDS = {
    "breakthrough", "growth", "surge", "record", "profit", "gains", "gain", "rise", "rising",
    "soar", "innovative", "innovation", "milestone", "upgrade", "approved", "boost", "strong",
    "expand", "expansion", "faster", "cheaper", "efficient", "adoption", "optimistic", "rally",
    "launch", "leading", "success", "profitable", "breakout", "accelerate", "recovery", "boom",
}

NEGATIVE_WORDS = {
    "decline", "drop", "fall", "falling", "loss", "losses", "risk", "risks", "concern", "concerns",
    "lawsuit", "fine", "ban", "delay", "delayed", "cut", "cuts", "layoff", "layoffs", "crash",
    "slump", "shortage", "warn", "warning", "probe", "investigation", "threat", "breach", "outage",
    "deficit", "debt", "inflation", "regulatory", "volatile", "volatility", "uncertainty", "tariff",
}

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were", "will", "have",
    "has", "had", "not", "but", "into", "about", "over", "after", "before", "between", "their",
    "they", "them", "its", "his", "her", "our", "your", "more", "most", "such", "also", "been",
    "being", "which", "when", "where", "what", "who", "how", "than", "then", "only", "very",
    "new", "says", "said", "year", "years", "month", "week", "today", "report", "reports",
    "according", "could", "would", "should", "can", "may", "might", "still", "some", "many",
    "first", "last", "next", "make", "made", "used", "using", "across", "while", "through",
}

CATEGORY_RULES: list[tuple[str, set[str]]] = [
    ("AI & Tech", {"ai", "llm", "gpu", "chip", "chips", "nvidia", "openai", "google", "meta", "software", "cloud", "model", "robot", "robotics", "quantum", "cyber", "apple", "microsoft", "startup", "battery", "semiconductor", "compute", "agent"}),
    ("Markets", {"stock", "stocks", "market", "markets", "fed", "rate", "rates", "bond", "earnings", "ipo", "revenue", "billion", "trillion", "nasdaq", "nifty", "sensex", "dollar", "inflation", "investor", "equity", "crypto", "bitcoin"}),
    ("Science", {"climate", "energy", "fusion", "space", "nasa", "isro", "battery", "biotech", "health", "medicine", "vaccine", "physics", "research", "solid-state", "solar", "cancer", "gene"}),
    ("India", {"india", "indian", "mumbai", "bengaluru", "delhi", "upi", "rbi", "sebi", "nifty", "sensex", "tata", "reliance", "infosys", "isro", "rupee", "fintech"}),
    ("World", {"global", "trade", "tariff", "eu", "europe", "china", "us", "treaty", "election", "policy", "regulation", "summit", "war", "diplomacy", "un"}),
]


def infer_category(topic: str, text: str = "") -> str:
    tokens = set(re.findall(r"[a-zA-Z0-9\-]+", f"{topic} {text}".lower()))
    best_cat = "General"
    best_score = 0
    for category, keywords in CATEGORY_RULES:
        score = len(tokens & keywords)
        if score > best_score:
            best_score = score
            best_cat = category
    return best_cat


def count_syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def compute_readability(markdown_text: str) -> tuple[float, int, int]:
    """Return (flesch_kincaid_grade, word_count, reading_time_minutes)."""
    plain = re.sub(r"```[\s\S]*?```", " ", markdown_text)
    plain = re.sub(r"https?://\S+", "", plain)
    plain = re.sub(r"[#*_>`\[\]()]", " ", plain)
    words = re.findall(r"\b[A-Za-z0-9'-]+\b", plain)
    word_count = len(words)
    if word_count == 0:
        return 8.0, 0, 1
    sentences = max(1, len(re.findall(r"[.!?]+", plain)))
    syllables = sum(count_syllables(w) for w in words)
    grade = 0.39 * (word_count / sentences) + 11.8 * (syllables / word_count) - 15.59
    grade = round(max(4.0, min(18.0, grade)), 1)
    reading_time = max(1, round(word_count / 215))
    return grade, word_count, reading_time


def analyze_sentiment(text: str) -> SentimentBreakdown:
    words = re.findall(r"\b[a-z]+\b", text.lower())
    if not words:
        return SentimentBreakdown()
    pos = sum(1 for w in words if w in POSITIVE_WORDS)
    neg = sum(1 for w in words if w in NEGATIVE_WORDS)
    total_signal = pos + neg
    if total_signal == 0:
        return SentimentBreakdown(label="Neutral", score=0.0, positive_pct=25, neutral_pct=55, negative_pct=20)
    score = round((pos - neg) / max(4, total_signal), 2)
    score = max(-1.0, min(1.0, score))
    pos_share = min(80, int(round((pos / total_signal) * 65)) + 10)
    neg_share = min(80, int(round((neg / total_signal) * 65)) + 10)
    neu_share = max(10, 100 - pos_share - neg_share)
    # Normalize to 100
    diff = 100 - (pos_share + neg_share + neu_share)
    neu_share += diff
    if score >= 0.25:
        label = "Positive"
    elif score <= -0.25:
        label = "Cautious"
    elif pos >= 2 and neg >= 2:
        label = "Mixed"
    else:
        label = "Neutral"
    return SentimentBreakdown(
        label=label,
        score=score,
        positive_pct=pos_share,
        neutral_pct=neu_share,
        negative_pct=neg_share,
    )


def extract_entities(text: str, topic: str = "", limit: int = 10) -> list[str]:
    """Extract capitalized multi-word or notable proper noun phrases."""
    candidates = re.findall(r"\b(?:[A-Z][a-zA-Z0-9]+(?:\s+[A-Z][a-zA-Z0-9]+){0,2})\b", text)
    ignore = {
        "The", "This", "That", "These", "Those", "Why", "What", "How", "When", "Where",
        "Key", "Executive", "Summary", "Sources", "Bottom", "Line", "Big", "Picture",
        "Bull", "Bear", "Case", "Outlook", "Takeaways", "Sources Cited", "Update",
        "Briefing", "Edition", "Dispatch", "Monday", "Tuesday", "Wednesday", "Thursday",
        "Friday", "Saturday", "Sunday", "January", "February", "March", "April", "May",
        "June", "July", "August", "September", "October", "November", "December",
        "Anchor", "Analyst", "Smart", "Brevity", "Watch", "Numbers", "Analysis", "Facts",
    }
    counter: Counter[str] = Counter()
    topic_words = set(topic.lower().split())
    for c in candidates:
        cleaned = c.strip()
        if len(cleaned) < 3 or cleaned in ignore:
            continue
        if cleaned.lower() in STOPWORDS:
            continue
        weight = 2 if cleaned.lower() in topic_words else 1
        counter[cleaned] += weight
    return [name for name, _ in counter.most_common(limit)]


def extract_numeric_metrics(text: str, limit: int = 4) -> list[MetricCallout]:
    """Pull standout numeric figures ($, %, B/M/T, Wh/kg, etc.) with context."""
    pattern = re.compile(
        r"((?:[$€£₹]\s?\d+(?:[.,]\d+)?\s?(?:trillion|billion|million|thousand|[TBMK])?)|"
        r"(?:\d+(?:[.,]\d+)?%)|"
        r"(?:\d+(?:[.,]\d+)?\s?(?:billion|million|trillion|GW|MW|GWh|Wh/kg|nm|Gbps|x\b)))",
        re.IGNORECASE,
    )
    seen: set[str] = set()
    callouts: list[MetricCallout] = []
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
    for sent in sentences:
        s = sent.strip(" -*#\t")
        if len(s) < 20 or len(s) > 260:
            continue
        for match in pattern.finditer(s):
            val = re.sub(r"\s+", " ", match.group(1)).strip()
            norm = val.lower()
            if norm in seen or len(val) > 24:
                continue
            seen.add(norm)
            label = " ".join(w for w in re.findall(r"[A-Za-z]+", s)[:4]).title()
            if not label:
                label = "Key Figure"
            callouts.append(MetricCallout(label=label, value=val, context=s[:140]))
            if len(callouts) >= limit:
                return callouts
    return callouts


def compute_word_diff(
    left_text: str,
    right_text: str,
    *,
    left_label: str = "Writer Draft",
    right_label: str = "Fact-Checked Final",
) -> DiffResponse:
    """Compute a word-level inline diff between two markdown documents."""
    left_tokens = re.findall(r"\S+|\n", left_text)
    right_tokens = re.findall(r"\S+|\n", right_text)
    matcher = difflib.SequenceMatcher(a=left_tokens, b=right_tokens, autojunk=False)
    segments: list[DiffSegment] = []
    added = 0
    removed = 0

    def push(kind: str, tokens: list[str]) -> None:
        if not tokens:
            return
        text = " ".join(tokens).replace(" \n ", "\n").replace("\n ", "\n").replace(" \n", "\n")
        if segments and segments[-1].kind == kind:
            sep = "" if (segments[-1].text.endswith("\n") or text.startswith("\n")) else " "
            segments[-1].text += sep + text
        else:
            segments.append(DiffSegment(kind=kind, text=text))  # type: ignore[arg-type]

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            push("equal", left_tokens[i1:i2])
        elif tag == "insert":
            chunk = right_tokens[j1:j2]
            added += sum(1 for t in chunk if t != "\n")
            push("added", chunk)
        elif tag == "delete":
            chunk = left_tokens[i1:i2]
            removed += sum(1 for t in chunk if t != "\n")
            push("removed", chunk)
        elif tag == "replace":
            lchunk = left_tokens[i1:i2]
            rchunk = right_tokens[j1:j2]
            removed += sum(1 for t in lchunk if t != "\n")
            added += sum(1 for t in rchunk if t != "\n")
            push("removed", lchunk)
            push("added", rchunk)

    ratio = round(1.0 - matcher.ratio(), 3)
    return DiffResponse(
        left_label=left_label,
        right_label=right_label,
        added_words=added,
        removed_words=removed,
        change_ratio=ratio,
        segments=segments,
    )


def render_email_html(edition: EditionDetail) -> str:
    """Render a standalone, email-client-ready broadsheet HTML newsletter."""

    def inline_md(text: str) -> str:
        s = html.escape(text)
        s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
        s = re.sub(r"\*(.+?)\*", r"<em>\1</em>", s)
        s = re.sub(r"`(.+?)`", r"<code style='background:#f1ece2;padding:1px 4px;border-radius:3px;'>\1</code>", s)
        return s

    body_blocks: list[str] = []
    in_list = False
    for raw_line in edition.final_markdown.splitlines():
        line = raw_line.strip()
        if not line:
            if in_list:
                body_blocks.append("</ul>")
                in_list = False
            continue
        if line.startswith("# "):
            continue  # rendered in masthead
        if line.startswith("## "):
            if in_list:
                body_blocks.append("</ul>")
                in_list = False
            body_blocks.append(
                f"<h2 style='font-family:Georgia,serif;font-size:20px;color:#141413;border-bottom:1px solid #d9d3c7;padding-bottom:6px;margin:26px 0 12px;'>{inline_md(line[3:])}</h2>"
            )
        elif line.startswith("### "):
            if in_list:
                body_blocks.append("</ul>")
                in_list = False
            body_blocks.append(
                f"<h3 style='font-family:Georgia,serif;font-size:16px;color:#B83227;text-transform:uppercase;letter-spacing:0.06em;margin:18px 0 8px;'>{inline_md(line[4:])}</h3>"
            )
        elif line.startswith(("- ", "* ")):
            if not in_list:
                body_blocks.append("<ul style='padding-left:20px;margin:8px 0 14px;color:#272624;'>")
                in_list = True
            body_blocks.append(f"<li style='margin-bottom:8px;line-height:1.6;'>{inline_md(line[2:])}</li>")
        elif line.startswith("---"):
            if in_list:
                body_blocks.append("</ul>")
                in_list = False
            body_blocks.append("<hr style='border:none;border-top:1px solid #d9d3c7;margin:24px 0;' />")
        else:
            if in_list:
                body_blocks.append("</ul>")
                in_list = False
            body_blocks.append(
                f"<p style='font-family:Georgia,serif;font-size:16px;line-height:1.68;color:#272624;margin:0 0 14px;'>{inline_md(line)}</p>"
            )
    if in_list:
        body_blocks.append("</ul>")

    sources_html = "".join(
        f"<li style='margin-bottom:6px;font-size:13px;'>"
        f"<a href='{html.escape(s.url)}' style='color:#1E5B6B;text-decoration:none;'>[{s.id}] {html.escape(s.title)}</a> "
        f"<span style='color:#77746e;'>— {html.escape(s.domain)}</span></li>"
        for s in edition.sources
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>{html.escape(edition.title)}</title>
</head>
<body style="margin:0;padding:24px;background:#F8F5EE;color:#141413;font-family:Georgia,'Times New Roman',serif;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:660px;margin:0 auto;background:#FFFFFF;border:1px solid #DED8CC;">
    <tr>
      <td style="padding:28px 36px 20px;border-bottom:3px double #141413;">
        <div style="font-family:Arial,sans-serif;font-size:11px;letter-spacing:0.16em;text-transform:uppercase;color:#B83227;font-weight:700;margin-bottom:8px;">
          DispatchOS &bull; {html.escape(edition.category)} Edition &bull; Trust Score {edition.metrics.trust_score}/100
        </div>
        <h1 style="font-size:32px;line-height:1.18;margin:0 0 10px;color:#141413;">{html.escape(edition.title)}</h1>
        <p style="font-size:16px;font-style:italic;color:#52514E;margin:0 0 12px;">{html.escape(edition.subtitle)}</p>
        <div style="font-family:Arial,sans-serif;font-size:12px;color:#77746E;">
          {edition.metrics.reading_time_minutes} min read &bull; {len(edition.sources)} verified sources &bull; {html.escape(edition.created_at[:10])}
        </div>
      </td>
    </tr>
    <tr>
      <td style="padding:24px 36px;">
        {''.join(body_blocks)}
      </td>
    </tr>
    <tr>
      <td style="padding:20px 36px 28px;background:#F5F2EB;border-top:1px solid #DED8CC;font-family:Arial,sans-serif;">
        <div style="font-size:11px;text-transform:uppercase;letter-spacing:0.12em;color:#52514E;font-weight:700;margin-bottom:10px;">Verified Sources</div>
        <ul style="padding-left:16px;margin:0;color:#52514E;">{sources_html}</ul>
        <p style="font-size:11px;color:#8A8780;margin:16px 0 0;">Generated autonomously by DispatchOS multi-agent newsroom ({html.escape(edition.provider)} / {html.escape(edition.model)}).</p>
      </td>
    </tr>
  </table>
</body>
</html>"""
