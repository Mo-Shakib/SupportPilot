import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Tenant


def load_records(filename: str) -> list[dict]:
    return json.loads(Path(__file__).with_name(filename).read_text(encoding="utf-8"))


def shopnova_id(db: Session) -> int:
    tenant = db.scalar(select(Tenant).where(Tenant.slug == "shopnova"))
    if tenant is None:
        tenant = Tenant(name="ShopNova", slug="shopnova")
        db.add(tenant)
        db.flush()
    return tenant.id
