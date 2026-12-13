"""Embed the fictional ShopNova help center and refresh it by article title."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_engine, init_db
from ..models import KBArticle
from ..services.kb_service import embed_articles, search_knowledge_base
from .common import load_records, shopnova_id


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
        elif article.get("embedding_model") == "postgres":
            # Text search can use existing articles without replacing vectors or edits.
            continue
        row.category = article["category"]
        row.body = article["body"]
        row.embedding = article["embedding"]
        row.embedding_model = article.get("embedding_model", "nomic-embed-text")
    return tenant_id


def main() -> None:
    init_db()
    articles = load_records("kb_articles.json")
    # Finish the local inference work before opening a write transaction.
    embed_articles(articles)
    with Session(get_engine()) as db:
        with db.begin():
            tenant_id = seed_kb(db, articles)
        print(f"Loaded {len(articles)} ShopNova articles.")
        query = "where is my order"
        print(f"Top results for {query!r}")
        for result in search_knowledge_base(db, query, tenant_id=tenant_id):
            print(f"[{result.category}] {result.title}")


if __name__ == "__main__":
    main()
