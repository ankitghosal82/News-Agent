"""Dual-voice audio briefing generator using edge-tts with filesystem caching."""

from __future__ import annotations

from pathlib import Path

from app.core.config import get_settings
from app.core.logging import logger
from app.models.schemas import PodcastLine

ANCHOR_VOICE = "en-US-AndrewNeural"
ANALYST_VOICE = "en-US-AriaNeural"


async def generate_podcast_mp3(edition_id: str, lines: list[PodcastLine]) -> Path | None:
    """Synthesize a dual-voice MP3 podcast briefing from structured script lines."""
    settings = get_settings()
    if not settings.enable_edge_tts or not lines:
        return None

    out_path = settings.audio_dir / f"{edition_id}.mp3"
    if out_path.exists() and out_path.stat().st_size > 1000:
        return out_path

    try:
        import edge_tts

        audio_chunks: list[bytes] = []
        for line in lines[:24]:
            text = (line.text or "").strip()
            if not text:
                continue
            voice = ANCHOR_VOICE if line.speaker == "Anchor" else ANALYST_VOICE
            communicate = edge_tts.Communicate(text, voice=voice, rate="+4%")
            async for chunk in communicate.stream():
                if chunk.get("type") == "audio" and chunk.get("data"):
                    audio_chunks.append(chunk["data"])

        if not audio_chunks:
            return None

        out_path.write_bytes(b"".join(audio_chunks))
        return out_path
    except Exception as exc:
        logger.info(f"edge-tts synthesis unavailable for {edition_id}: {exc}")
        return None
