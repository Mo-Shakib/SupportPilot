"""One-time Neon bootstrap. Read secrets privately, outside the local .env file."""

import argparse
import os
from getpass import getpass

import httpx
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError
from sqlalchemy.orm import Session

from ..database import get_engine, init_db
from ..services.kb_service import embed_articles
from .common import load_records
from .seed_kb import seed_kb
from .seed_tickets import seed_tickets
from .seed_users import CREDENTIALS, seed_users

CLOUD_CREDENTIALS = CREDENTIALS.with_name(".demo.cloud.env")


def main(provider: str = "gemini") -> None:
    database = getpass("Neon PostgreSQL connection string (hidden): ").strip()
    try:
        url = make_url(database)
    except ArgumentError:
        raise SystemExit("Expected a PostgreSQL URL.") from None
    if (
        url.drivername != "postgresql"
        or not url.host
        or url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}
    ):
        raise SystemExit("Use the Neon postgresql:// connection string including sslmode=require.")
    if provider == "gemini":
        key = getpass("Gemini API key (hidden): ").strip()
        if not key:
            raise SystemExit("Gemini API key is required.")
        os.environ["GEMINI_API_KEY"] = key
    else:
        os.environ["GROQ_RETRIEVAL"] = "postgres"
    os.environ.update(DATABASE_URL=database, LLM_PROVIDER=provider)
    init_db()
    articles = load_records("kb_articles.json")
    try:
        embed_articles(articles)
    except httpx.HTTPStatusError as exc:
        raise SystemExit(
            f"Gemini returned HTTP {exc.response.status_code}. Check key access and quota."
        ) from None
    with Session(get_engine()) as db, db.begin():
        seed_kb(db, articles)
        seed_tickets(db)
        seed_users(db, CLOUD_CREDENTIALS)
    print(
        f"ShopNova ready. Loaded {len(articles)} articles. Passwords in backend/.demo.cloud.env"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=["gemini", "groq"], default="gemini")
    main(parser.parse_args().provider)
