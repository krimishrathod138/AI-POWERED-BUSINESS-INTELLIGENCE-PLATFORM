from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai import service as ai_service
from app.ai.fallback import SUPPORTED, suggestions
from app.ai.providers import get_provider
from app.api.deps import WorkspaceContext, ws_analyst, ws_viewer
from app.core.database import get_db
from app.models import AIConversation, Dataset, SavedQuery
from app.services import insights_service

router = APIRouter(prefix="/workspaces/{workspace_id}/ai", tags=["AI Analyst"])


class ConversationIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    dataset_ids: list[str] = Field(default_factory=list, max_length=10)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    dataset_ids: list[str] | None = Field(default=None, max_length=10)


class SaveQueryIn(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    question: str | None = Field(default=None, max_length=1000)
    sql: str = Field(min_length=6, max_length=10000)
    dataset_ids: list[str] = Field(default_factory=list)


def _check_datasets(db: Session, ws: str, ids: list[str] | None) -> None:
    if not ids:
        return
    found = set(db.scalars(select(Dataset.id).where(Dataset.workspace_id == ws, Dataset.id.in_(ids))))
    if set(ids) - found:
        raise HTTPException(404, "Dataset not found")


def _msg(m):
    return {"id": m.id, "role": m.role, "content": m.content, "payload": m.payload, "created_at": m.created_at}


@router.get("/status")
def status(dataset_ids: list[str] | None = Query(default=None, max_length=10), ctx: WorkspaceContext = Depends(ws_viewer),
           db: Session = Depends(get_db)):
    st = get_provider().status()
    st["fallback"] = "deterministic analytics engine"
    st["supported_questions"] = SUPPORTED
    # questions the engine can answer for *this* workspace's data (e.g. spend/vendor questions for a purchase register)
    try:
        _check_datasets(db, ctx.id, dataset_ids)
        actx = ai_service.build_context(db, ctx.id, dataset_ids)
        st["suggested_questions"] = suggestions(actx, 8) if actx.datasets else []
    except HTTPException:
        raise
    except Exception:  # suggestions are a convenience – never fail the status call because a dataset can't be loaded
        st["suggested_questions"] = SUPPORTED[:6]
    return st


@router.get("/conversations")
def list_conversations(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    rows = db.scalars(select(AIConversation).where(AIConversation.workspace_id == ctx.id, AIConversation.user_id == ctx.user.id)
                      .order_by(AIConversation.updated_at.desc()).limit(100))
    return [{"id": c.id, "title": c.title, "dataset_ids": c.dataset_ids, "updated_at": c.updated_at} for c in rows]


@router.post("/conversations", status_code=201)
def create_conversation(body: ConversationIn, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    _check_datasets(db, ctx.id, body.dataset_ids)
    c = AIConversation(workspace_id=ctx.id, user_id=ctx.user.id, title=body.title or "New conversation", dataset_ids=body.dataset_ids)
    db.add(c)
    db.commit()
    return {"id": c.id, "title": c.title, "dataset_ids": c.dataset_ids, "messages": []}


@router.get("/conversations/{conversation_id}")
def get_conversation(conversation_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    c = ai_service.get_conversation(db, ctx.id, ctx.user.id, conversation_id)
    return {"id": c.id, "title": c.title, "dataset_ids": c.dataset_ids, "messages": [_msg(m) for m in c.messages]}


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(conversation_id: str, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    db.delete(ai_service.get_conversation(db, ctx.id, ctx.user.id, conversation_id))
    db.commit()


@router.post("/conversations/{conversation_id}/messages")
def ask(conversation_id: str, body: AskIn, ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    c = ai_service.get_conversation(db, ctx.id, ctx.user.id, conversation_id)
    _check_datasets(db, ctx.id, body.dataset_ids)
    return _msg(ai_service.ask(db, ctx.id, c, body.question.strip(), body.dataset_ids))


@router.get("/executive-summary")
def executive_summary(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    res = insights_service.workspace_insights(db, ctx.id)
    return {"summary": ai_service.executive_summary(db, ctx.id, res["insights"], res["overview"]),
            "insights": res["insights"][:10], "overview": res["overview"]}


@router.get("/saved-queries")
def saved_queries(ctx: WorkspaceContext = Depends(ws_viewer), db: Session = Depends(get_db)):
    rows = db.scalars(select(SavedQuery).where(SavedQuery.workspace_id == ctx.id).order_by(SavedQuery.created_at.desc()))
    return [{"id": q.id, "name": q.name, "question": q.question, "sql": q.sql, "dataset_ids": q.dataset_ids, "created_at": q.created_at} for q in rows]


@router.post("/saved-queries", status_code=201)
def save_query(body: SaveQueryIn, ctx: WorkspaceContext = Depends(ws_analyst), db: Session = Depends(get_db)):
    _check_datasets(db, ctx.id, body.dataset_ids)
    q = SavedQuery(workspace_id=ctx.id, name=body.name, question=body.question, sql=body.sql, dataset_ids=body.dataset_ids, created_by=ctx.user.id)
    db.add(q)
    db.commit()
    return {"id": q.id}
