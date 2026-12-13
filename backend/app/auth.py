"""Password login and tenant-scoped, short-lived bearer tokens."""

from datetime import datetime, timedelta, timezone

from bcrypt import checkpw
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import Settings
from .database import get_db
from .models import Tenant, User

router = APIRouter(prefix="/auth", tags=["auth"])
bearer = HTTPBearer(auto_error=False)
TOKEN_LIFETIME = timedelta(minutes=30)


class Login(BaseModel):
    tenant: str = Field(default="shopnova", min_length=1, max_length=100)
    email: str = Field(min_length=1, max_length=254)
    password: SecretStr


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = int(TOKEN_LIFETIME.total_seconds())
    role: str


def signing_key() -> str:
    secret = Settings().jwt_secret
    key = secret.get_secret_value() if secret else ""
    if len(key.strip()) < 32 or key.startswith("change-me"):
        raise HTTPException(503, "Configure a private JWT_SECRET before using authentication")
    return key


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Invalid or missing credentials", headers={"WWW-Authenticate": "Bearer"}
    )


@router.post("/login")
def login(credentials: Login, db: Session = Depends(get_db)) -> Token:
    user = db.scalar(
        select(User)
        .join(Tenant)
        .where(Tenant.slug == credentials.tenant, User.email == credentials.email.strip().lower())
    )
    password = credentials.password.get_secret_value()
    if (
        not user
        or len(password.encode()) > 72
        or not checkpw(password.encode(), user.hashed_password.encode())
    ):
        raise unauthorized()
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": str(user.id), "tenant_id": user.tenant_id, "iat": now, "exp": now + TOKEN_LIFETIME},
        signing_key(),
        algorithm="HS256",
    )
    return Token(access_token=token, role=user.role)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise unauthorized()
    try:
        claims = jwt.decode(
            credentials.credentials,
            signing_key(),
            algorithms=["HS256"],
            options={"require_exp": True, "require_sub": True, "require_iat": True},
        )
        user_id = int(claims["sub"])
    except (JWTError, TypeError, ValueError) as exc:
        raise unauthorized() from exc
    user = db.get(User, user_id)
    if not user or user.tenant_id != claims.get("tenant_id"):
        raise unauthorized()
    return user


def reviewer(user: User = Depends(current_user)) -> User:
    # Use the current database role so a demotion takes effect on the next request.
    if user.role not in {"admin", "agent"}:
        raise HTTPException(403, "An agent or admin is required")
    return user


@router.get("/me")
def profile(user: User = Depends(current_user), db: Session = Depends(get_db)) -> dict[str, str]:
    tenant = db.get(Tenant, user.tenant_id)
    return {"email": user.email, "role": user.role, "tenant": tenant.name}
