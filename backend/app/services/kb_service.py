import re
from functools import lru_cache
from statistics import fmean

from langchain_ollama import OllamaEmbeddings
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import ModelSettings
from ..models import KBArticle
from . import gemini


@lru_cache
def embedding_model() -> OllamaEmbeddings:
    return OllamaEmbeddings(model="nomic-embed-text", client_kwargs={"timeout": 90})


def _text_search(db: Session, query: str, tenant_id: int, limit: int) -> list[KBArticle]:
    """Rank existing article text without requiring a second hosted provider."""
    words = dict.fromkeys(re.findall(r"\w+", query.lower()))
    terms = [word for word in words if word != "or" and len(word) <= 100][:80]
    if not terms:
        return []
    search = func.websearch_to_tsquery("english", " OR ".join(terms))
    title = func.to_tsvector("english", KBArticle.title)
    body = func.to_tsvector("english", KBArticle.body)
    rank = 4 * func.ts_rank(title, search) + func.ts_rank(body, search)
    statement = (
        select(KBArticle)
        .where(
            KBArticle.tenant_id == tenant_id,
            title.bool_op("@@")(search) | body.bool_op("@@")(search),
        )
        .order_by(rank.desc(), KBArticle.id)
        .limit(limit)
    )
    return list(db.scalars(statement))


def search_knowledge_base(
    db: Session, query: str, *, tenant_id: int, limit: int = 3
) -> list[KBArticle]:
    """Find relevant help articles within one tenant."""
    if not query.strip() or limit < 1:
        return []
    settings = ModelSettings()
    if settings.embedding_name is None:
        return _text_search(db, query, tenant_id, limit)
    if settings.embedding_name == "gemini-embedding-2":
        vector = gemini.embed(settings, [f"task: search result | query: {query.strip()}"])[0]
    else:
        vector = embedding_model().embed_query(f"search_query: {query.strip()}")
    statement = (
        select(KBArticle)
        .where(
            KBArticle.tenant_id == tenant_id,
            KBArticle.embedding_model == settings.embedding_name,
            KBArticle.embedding.is_not(None),
        )
        .order_by(KBArticle.embedding.cosine_distance(vector), KBArticle.id)
        .limit(limit)
    )
    return list(db.scalars(statement))


def embed_articles(articles: list[dict]) -> None:
    """Tag the vectors at creation so equal dimensions cannot mix model spaces."""
    settings = ModelSettings()
    if settings.embedding_name is None:
        for article in articles:
            article.update(embedding=None, embedding_model="postgres")
        return
    if settings.embedding_name == "gemini-embedding-2":
        for offset in range(0, len(articles), 10):
            batch = articles[offset : offset + 10]
            texts = [
                f"title: {a['title']} | text: {a['category']} {', '.join(a['keywords'])}\n{a['body']}"
                for a in batch
            ]
            for article, vector in zip(batch, gemini.embed(settings, texts), strict=True):
                article["embedding"] = vector
    else:
        for article in articles:
            article["embedding"] = embed_article(article)
    for article in articles:
        article["embedding_model"] = settings.embedding_name


def embed_article(article: dict) -> list[float]:
    """Blend a short title for intent with the mean of the paragraph vectors."""
    heading = f"{article['category']} | {article['title']} | {', '.join(article['keywords'])}"
    chunks = [
        f"search_document: {heading}\n{paragraph.strip()}"
        for paragraph in article["body"].split("\n\n")
        if paragraph.strip()
    ]
    inputs = [f"search_document: {article['title']}", *chunks]
    vectors = embedding_model().embed_documents(inputs)
    if not chunks or len(vectors) != len(inputs) or any(len(v) != 768 for v in vectors):
        raise ValueError(f"Invalid embeddings for {article['title']}")
    title, *paragraphs = vectors
    return [
        0.4 * heading_value + 0.6 * fmean(values)
        for heading_value, *values in zip(title, *paragraphs, strict=True)
    ]
