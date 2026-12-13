from fastapi import APIRouter, HTTPException, Query
from httpx import HTTPError
from ollama import ResponseError
from sqlalchemy import select

from ..agent.guardrails import redact
from ..models import KBArticle
from ..schemas import ArticleInput, ArticleResult
from ..services.kb_service import embed_articles, search_knowledge_base
from .deps import Database, Reader, Reviewer

router = APIRouter(prefix="/api/kb", tags=["knowledge base"])


@router.get("/search")
def search(
    db: Database, user: Reader, q: str = Query(min_length=1, max_length=500)
) -> list[ArticleResult]:
    if not q.strip():
        raise HTTPException(422, "Enter a search term")
    try:
        return search_knowledge_base(db, redact(q), tenant_id=user.tenant_id)
    except (ConnectionError, HTTPError, ResponseError, ValueError) as exc:
        raise HTTPException(503, "Knowledge search is unavailable") from exc


@router.post("/articles")
def publish(payload: ArticleInput, db: Database, user: Reviewer) -> ArticleResult:
    if db.scalar(select(KBArticle.id).filter_by(tenant_id=user.tenant_id, title=payload.title)):
        raise HTTPException(409, "An article with this title already exists")
    fields = payload.model_dump()
    if any(redact(text) != text for text in [payload.title, payload.body, *payload.keywords]):
        raise HTTPException(422, "Remove personal details before publishing")
    try:
        embed_articles([fields])
    except (ConnectionError, HTTPError, ResponseError, ValueError) as exc:
        raise HTTPException(503, "Article embedding is unavailable") from exc
    fields.pop("keywords")
    article = KBArticle(tenant_id=user.tenant_id, **fields)
    db.add(article)
    db.commit()
    return article
