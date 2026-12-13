from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health() -> dict[str, str]:
    """Report API liveness independently of the database and local models."""
    return {"status": "ok"}
