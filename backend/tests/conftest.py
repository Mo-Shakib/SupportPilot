import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.schema import CreateSchema

from app.models import Base


@pytest.fixture
def db():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL tests")

    # DDL and data share one uncommitted transaction, isolated from application tables.
    engine = create_engine(url)
    schema = f"test_{uuid4().hex}"
    try:
        with engine.connect() as connection:
            connection.execute(CreateSchema(schema))
            connection.execution_options(schema_translate_map={None: schema})
            Base.metadata.create_all(connection)
            with Session(connection, join_transaction_mode="create_savepoint") as session:
                yield session
    finally:
        engine.dispose()
