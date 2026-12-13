from functools import lru_cache

from langchain_ollama import OllamaEmbeddings
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import KBArticle


@lru_cache
def embedding_model() -> OllamaEmbeddings:
    return OllamaEmbeddings(model="nomic-embed-text", client_kwargs={"timeout": 90})


def search_knowledge_base(
    db: Session, query: str, *, tenant_id: int, limit: int = 3
) -> list[KBArticle]:
    """Find the closest embedded help articles within one tenant."""
    if not query.strip() or limit < 1:
        return []
    vector = embedding_model().embed_query(f"search_query: {query.strip()}")
    statement = (
        select(KBArticle)
        .where(KBArticle.tenant_id == tenant_id, KBArticle.embedding.is_not(None))
        .order_by(KBArticle.embedding.cosine_distance(vector), KBArticle.id)
        .limit(limit)
    )
    return list(db.scalars(statement))
