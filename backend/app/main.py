from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api.health import router as health_router
from .api.tickets import router as tickets_router
from .auth import router as auth_router
from .database import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="SupportPilot", lifespan=lifespan)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(tickets_router)
