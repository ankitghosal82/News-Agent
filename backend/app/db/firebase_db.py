"""Optional Firebase Firestore persistence backend for DispatchOS.

Implements the same repository interface as NewsroomDB (SQLite), allowing
seamless switching via STORAGE_BACKEND=firebase or FIREBASE_CREDENTIALS_JSON.
"""

from __future__ import annotations

import json
import uuid
from typing import Any

from app.core.config import get_settings
from app.core.logging import logger
from app.models.schemas import (
    AnalyticsOverview,
    BeatCreateRequest,
    BeatItem,
    ChatMessage,
    EditionDetail,
    EditionSummary,
    utc_now_iso,
)


class FirebaseNewsroomDB:
    """Cloud Firestore repository matching NewsroomDB's interface."""

    def __init__(self, credentials_json: str = "", project_id: str = "") -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        if not firebase_admin._apps:
            if credentials_json.strip().startswith("{"):
                cred = credentials.Certificate(json.loads(credentials_json))
                firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
            elif credentials_json.strip():
                cred = credentials.Certificate(credentials_json.strip())
                firebase_admin.initialize_app(cred, {"projectId": project_id} if project_id else None)
            else:
                firebase_admin.initialize_app()

        self.client = firestore.client()
        logger.info("Connected DispatchOS persistence to Firebase Firestore.")

    def init_schema(self) -> None:
        # Firestore is schemaless
        return

    # --- Editions ---

    def save_edition(self, edition: EditionDetail) -> EditionDetail:
        now = utc_now_iso()
        edition.updated_at = now
        if not edition.created_at:
            edition.created_at = now
        data = edition.model_dump()
        self.client.collection("editions").document(edition.id).set(data)
        if edition.beat_id:
            beat_ref = self.client.collection("beats").document(edition.beat_id)
            snap = beat_ref.get()
            if snap.exists:
                b = snap.to_dict() or {}
                beat_ref.update({
                    "run_count": int(b.get("run_count", 0)) + 1,
                    "last_run_at": now,
                    "last_edition_id": edition.id,
                })
        return edition

    def list_editions(
        self,
        *,
        search: str = "",
        bookmarked_only: bool = False,
        editorial_format: str = "",
        category: str = "",
        limit: int = 50,
    ) -> list[EditionSummary]:
        docs = self.client.collection("editions").order_by("created_at", direction="DESCENDING").limit(limit * 2).stream()
        results: list[EditionSummary] = []
        q = search.strip().lower()
        for doc in docs:
            d = doc.to_dict() or {}
            if bookmarked_only and not d.get("is_bookmarked"):
                continue
            if editorial_format and d.get("editorial_format") != editorial_format:
                continue
            if category and d.get("category") != category:
                continue
            if q:
                blob = f"{d.get('topic', '')} {d.get('title', '')} {d.get('subtitle', '')} {' '.join(d.get('tags', []))}".lower()
                if q not in blob:
                    continue
            results.append(EditionSummary.model_validate(d))
            if len(results) >= limit:
                break
        return results

    def get_edition(self, edition_id: str) -> EditionDetail | None:
        snap = self.client.collection("editions").document(edition_id).get()
        if not snap.exists:
            return None
        return EditionDetail.model_validate(snap.to_dict())

    def update_edition(
        self,
        edition_id: str,
        *,
        is_bookmarked: bool | None = None,
        tags: list[str] | None = None,
        title: str | None = None,
    ) -> EditionDetail | None:
        ed = self.get_edition(edition_id)
        if not ed:
            return None
        if is_bookmarked is not None:
            ed.is_bookmarked = is_bookmarked
        if tags is not None:
            ed.tags = [t.strip() for t in tags if t.strip()][:10]
        if title is not None and title.strip():
            ed.title = title.strip()
        return self.save_edition(ed)

    def delete_edition(self, edition_id: str) -> bool:
        ref = self.client.collection("editions").document(edition_id)
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    def count_editions(self) -> int:
        return sum(1 for _ in self.client.collection("editions").stream())

    # --- Chat ---

    def add_chat_message(
        self,
        edition_id: str,
        role: str,
        content: str,
        cited_source_ids: list[int] | None = None,
    ) -> ChatMessage:
        msg = ChatMessage(
            id=str(uuid.uuid4()),
            edition_id=edition_id,
            role=role,  # type: ignore[arg-type]
            content=content,
            cited_source_ids=cited_source_ids or [],
            created_at=utc_now_iso(),
        )
        self.client.collection("editions").document(edition_id).collection("chat").document(msg.id).set(msg.model_dump())
        return msg

    def list_chat_messages(self, edition_id: str) -> list[ChatMessage]:
        docs = (
            self.client.collection("editions")
            .document(edition_id)
            .collection("chat")
            .order_by("created_at")
            .stream()
        )
        return [ChatMessage.model_validate(d.to_dict()) for d in docs]

    # --- Beats ---

    def create_beat(self, req: BeatCreateRequest) -> BeatItem:
        beat = BeatItem(
            id=f"beat_{uuid.uuid4().hex[:10]}",
            name=req.name.strip(),
            topic_query=req.topic_query.strip(),
            category=req.category.strip() or "Technology",
            editorial_format=req.editorial_format,
            audience=req.audience,
            cadence=req.cadence,
            is_active=True,
            run_count=0,
            last_run_at=None,
            last_edition_id=None,
            created_at=utc_now_iso(),
        )
        self.client.collection("beats").document(beat.id).set(beat.model_dump())
        return beat

    def list_beats(self) -> list[BeatItem]:
        docs = self.client.collection("beats").order_by("created_at", direction="DESCENDING").stream()
        return [BeatItem.model_validate(d.to_dict()) for d in docs]

    def get_beat(self, beat_id: str) -> BeatItem | None:
        snap = self.client.collection("beats").document(beat_id).get()
        if not snap.exists:
            return None
        return BeatItem.model_validate(snap.to_dict())

    def delete_beat(self, beat_id: str) -> bool:
        ref = self.client.collection("beats").document(beat_id)
        if not ref.get().exists:
            return False
        ref.delete()
        return True

    # --- Preferences ---

    def set_preference(self, key: str, value: Any) -> None:
        self.client.collection("app_preferences").document(key).set({
            "value": value,
            "updated_at": utc_now_iso(),
        })

    def get_preferences(self) -> dict[str, Any]:
        docs = self.client.collection("app_preferences").stream()
        return {d.id: (d.to_dict() or {}).get("value") for d in docs}

    # --- Pipeline runs & analytics ---

    def record_pipeline_run(
        self,
        *,
        edition_id: str | None,
        topic: str,
        provider: str,
        status: str,
        total_latency_ms: int,
        source_count: int,
        trust_score: int,
        error_message: str | None = None,
    ) -> None:
        run_id = f"run_{uuid.uuid4().hex[:10]}"
        self.client.collection("pipeline_runs").document(run_id).set({
            "id": run_id,
            "edition_id": edition_id,
            "topic": topic,
            "provider": provider,
            "status": status,
            "total_latency_ms": total_latency_ms,
            "source_count": source_count,
            "trust_score": trust_score,
            "error_message": error_message,
            "created_at": utc_now_iso(),
        })

    def get_analytics(self) -> AnalyticsOverview:
        ed_docs = list(self.client.collection("editions").stream())
        total_beats = sum(1 for _ in self.client.collection("beats").stream())
        run_docs = list(
            self.client.collection("pipeline_runs")
            .order_by("created_at", direction="DESCENDING")
            .limit(12)
            .stream()
        )
        formats_breakdown: dict[str, int] = {}
        categories_breakdown: dict[str, int] = {}
        total_sources = 0
        total_claims = 0
        bookmarked = 0
        trust_scores: list[int] = []

        for doc in ed_docs:
            d = doc.to_dict() or {}
            fmt = d.get("editorial_format", "smart_brevity")
            cat = d.get("category", "General")
            formats_breakdown[fmt] = formats_breakdown.get(fmt, 0) + 1
            categories_breakdown[cat] = categories_breakdown.get(cat, 0) + 1
            if d.get("is_bookmarked"):
                bookmarked += 1
            total_sources += len(d.get("sources", []))
            total_claims += len(d.get("claims", []))
            trust_scores.append(int(d.get("trust_score", 80)))

        return AnalyticsOverview(
            total_editions=len(ed_docs),
            bookmarked_editions=bookmarked,
            total_sources_verified=total_sources,
            total_claims_audited=total_claims,
            average_trust_score=round(sum(trust_scores) / len(trust_scores), 1) if trust_scores else 0.0,
            total_beats=total_beats,
            formats_breakdown=formats_breakdown,
            categories_breakdown=categories_breakdown,
            recent_runs=[d.to_dict() or {} for d in run_docs],
        )


def build_firebase_db_if_configured() -> FirebaseNewsroomDB | None:
    settings = get_settings()
    if settings.storage_backend == "sqlite":
        return None
    if settings.storage_backend == "firebase" or settings.firebase_credentials_json.strip():
        try:
            return FirebaseNewsroomDB(
                credentials_json=settings.firebase_credentials_json,
                project_id=settings.firebase_project_id,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Firebase Firestore unavailable, falling back to SQLite: {exc}")
    return None
