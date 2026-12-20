import logging
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fpdf import FPDF
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.app.api.auth import require_auth
from backend.app.core.config import get_settings
from backend.app.core.database import SessionLocal, get_db
from backend.app.models import ResearchSession
from backend.app.schemas.research import (
    AuthStatus,
    LoginRequest,
    QuestionRequest,
    QuestionResponse,
    ResearchCreate,
    ResearchList,
    ResearchRead,
)
from backend.app.services.research import (
    answer_question,
    new_session,
    schedule_session,
)

logger = logging.getLogger(__name__)
public_router = APIRouter(prefix="/api/v1")
router = APIRouter(prefix="/api/v1", dependencies=[Depends(require_auth)])


def _get_session(database: Session, session_id: str) -> ResearchSession:
    session = database.get(ResearchSession, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Research session not found.")
    return session


@public_router.get("/healthz", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@public_router.get("/readyz", tags=["health"])
def ready() -> dict[str, str]:
    try:
        with SessionLocal() as database:
            database.execute(select(1))
    except Exception as exc:
        logger.exception("Database readiness check failed")
        raise HTTPException(status_code=503, detail="Database is unavailable.") from exc
    return {"status": "ready"}


@public_router.get("/auth/me", response_model=AuthStatus, tags=["authentication"])
def auth_status(request: Request) -> AuthStatus:
    auth_required = get_settings().app_password is not None
    return AuthStatus(
        auth_required=auth_required,
        authenticated=not auth_required or request.session.get("authenticated") is True,
    )


@public_router.post("/auth/login", response_model=AuthStatus, tags=["authentication"])
def login(request: Request, credentials: LoginRequest) -> AuthStatus:
    app_password = get_settings().app_password
    if not app_password:
        return AuthStatus(auth_required=False, authenticated=True)
    if not secrets.compare_digest(credentials.password, app_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect password.",
        )
    request.session.clear()
    request.session["authenticated"] = True
    return AuthStatus(auth_required=True, authenticated=True)


@public_router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT, tags=["authentication"])
def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/research",
    response_model=ResearchRead,
    status_code=status.HTTP_202_ACCEPTED,
    tags=["research"],
)
def create_research(
    request: ResearchCreate,
    database: Session = Depends(get_db),
) -> ResearchSession:
    count = database.scalar(
        select(func.count())
        .select_from(ResearchSession)
        .where(ResearchSession.status.in_(["queued", "running"]))
    )
    if (count or 0) >= 8:
        raise HTTPException(
            status_code=429,
            detail="Research queue is full. Wait for an active report to finish.",
        )
    session = new_session(request.topic, request.depth, request.newsletter_type)
    database.add(session)
    database.commit()
    database.refresh(session)
    schedule_session(session.id)
    return session


@router.get("/research", response_model=ResearchList, tags=["research"])
def list_research(
    limit: int = 30,
    offset: int = 0,
    database: Session = Depends(get_db),
) -> ResearchList:
    if not 1 <= limit <= 100 or offset < 0:
        raise HTTPException(status_code=422, detail="Limit must be 1-100 and offset non-negative.")
    items = database.scalars(
        select(ResearchSession)
        .order_by(ResearchSession.created_at.desc())
        .offset(offset)
        .limit(limit)
    ).all()
    total = database.scalar(select(func.count()).select_from(ResearchSession)) or 0
    return ResearchList(items=list(items), total=total)


@router.get("/research/{session_id}", response_model=ResearchRead, tags=["research"])
def get_research(
    session_id: str,
    database: Session = Depends(get_db),
) -> ResearchSession:
    return _get_session(database, session_id)


@router.get("/research/{session_id}/events", tags=["research"])
def get_events(
    session_id: str,
    after: int = 0,
    database: Session = Depends(get_db),
) -> list[dict]:
    if after < 0:
        raise HTTPException(status_code=422, detail="Event cursor must be non-negative.")
    session = _get_session(database, session_id)
    return (session.events or [])[after:]


@router.post(
    "/research/{session_id}/questions",
    response_model=QuestionResponse,
    tags=["research"],
)
def ask_question(
    session_id: str,
    request: QuestionRequest,
    database: Session = Depends(get_db),
) -> QuestionResponse:
    session = _get_session(database, session_id)
    try:
        answer, sources = answer_question(session, request.question)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Grounded question answering failed for session %s", session_id)
        raise HTTPException(
            status_code=502,
            detail="The configured model failed to answer from saved research.",
        ) from exc
    messages = list(session.messages or [])
    now = datetime.now(UTC).isoformat()
    messages.extend(
        [
            {"role": "user", "content": request.question, "created_at": now},
            {"role": "assistant", "content": answer, "created_at": now},
        ]
    )
    session.messages = messages[-100:]
    database.commit()
    return QuestionResponse(answer=answer, sources=sources)


def _markdown_filename(topic: str, extension: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", topic.casefold()).strip("-")[:48] or "research"
    return f"{slug}.{extension}"


@router.get("/research/{session_id}/export.md", tags=["exports"])
def export_markdown(session_id: str, database: Session = Depends(get_db)) -> Response:
    session = _get_session(database, session_id)
    if session.status != "completed" or not session.newsletter:
        raise HTTPException(status_code=409, detail="Report is not ready to export.")
    filename = _markdown_filename(session.topic, "md")
    return Response(
        content=session.newsletter,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/research/{session_id}/export.pdf", tags=["exports"])
def export_pdf(session_id: str, database: Session = Depends(get_db)) -> Response:
    session = _get_session(database, session_id)
    if session.status != "completed" or not session.newsletter:
        raise HTTPException(status_code=409, detail="Report is not ready to export.")
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=16)
    pdf.add_page()
    pdf.set_font("Helvetica", style="B", size=18)
    pdf.multi_cell(0, 10, text=session.topic.encode("latin-1", "replace").decode("latin-1"))
    if session.executive_summary:
        pdf.ln(3)
        pdf.set_font("Helvetica", style="I", size=11)
        summary = session.executive_summary.encode("latin-1", "replace").decode("latin-1")
        pdf.multi_cell(0, 6, text=summary)
    pdf.ln(5)
    pdf.set_font("Helvetica", size=10)
    for line in session.newsletter.splitlines():
        normalized = re.sub(r"[#*_`]", "", line).strip()
        normalized = normalized.encode("latin-1", "replace").decode("latin-1")
        if normalized:
            pdf.multi_cell(0, 5, text=normalized)
        else:
            pdf.ln(2)
    content = bytes(pdf.output())
    filename = _markdown_filename(session.topic, "pdf")
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )
