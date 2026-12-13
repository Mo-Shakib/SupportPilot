"""Embed the fictional ShopNova help center and refresh it by article title."""

from statistics import fmean

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_engine, init_db
from ..models import KBArticle
from ..services.kb_service import embedding_model, search_knowledge_base
from .common import load_records, shopnova_id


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


def seed_kb(db: Session, articles: list[dict]) -> int:
    tenant_id = shopnova_id(db)
    existing = {
        row.title: row
        for row in db.scalars(select(KBArticle).where(KBArticle.tenant_id == tenant_id))
    }
    for article in articles:
        title = article["title"]
        row = existing.get(title)
        if row is None:
            row = KBArticle(tenant_id=tenant_id, title=title)
            db.add(row)
        row.category = article["category"]
        row.body = article["body"]
        row.embedding = article["embedding"]
    return tenant_id


def main() -> None:
    init_db()
    articles = load_records("kb_articles.json")
    # Finish the local inference work before opening a write transaction.
    for article in articles:
        article["embedding"] = embed_article(article)
    with Session(get_engine()) as db:
        with db.begin():
            tenant_id = seed_kb(db, articles)
        print(f"Embedded {len(articles)} ShopNova articles.")
        query = "where is my order"
        print(f"Top results for {query!r}")
        for result in search_knowledge_base(db, query, tenant_id=tenant_id):
            print(f"[{result.category}] {result.title}")


if __name__ == "__main__":
    main()
