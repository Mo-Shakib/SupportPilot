"""Smoke-test the local services without creating tables or using cloud APIs."""

from pathlib import Path

import psycopg2
from dotenv import dotenv_values
from langchain_ollama import ChatOllama, OllamaEmbeddings
from redis import Redis


def main() -> None:
    env = dotenv_values(Path(__file__).with_name(".env"))
    if env.get("LLM_PROVIDER") != "ollama":
        raise SystemExit("Configure backend/.env for local Ollama before running this check.")

    connection = psycopg2.connect(env["DATABASE_URL"], connect_timeout=5)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT default_version FROM pg_available_extensions WHERE name = 'vector'")
            vector = cursor.fetchone()
            if not vector:
                raise SystemExit("The vector extension is missing from PostgreSQL.")
            print(f"PostgreSQL connected, pgvector {vector[0]} available")
    finally:
        connection.close()

    with Redis.from_url(env["REDIS_URL"], socket_timeout=5) as cache:
        if not cache.ping():
            raise SystemExit("Redis did not respond to PING.")
        print("Redis connected")

    embedding = OllamaEmbeddings(model="nomic-embed-text").embed_query("Where is my order?")
    if len(embedding) != 768:
        raise SystemExit(f"Expected 768 embedding dimensions, received {len(embedding)}.")
    print("nomic-embed-text returned 768 dimensions")

    chat = ChatOllama(model=env["OLLAMA_MODEL"], num_ctx=2048, num_predict=12, temperature=0)
    if not chat.invoke("Reply with the single word OK.").content.strip():
        raise SystemExit("Ollama returned an empty response.")
    print(f"{env['OLLAMA_MODEL']} generated a reply")


if __name__ == "__main__":
    main()
