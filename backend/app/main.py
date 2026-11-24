from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.db import Base, engine
from app.core.model_loader import load_models
from app.core.router_loader import include_all_routers


@asynccontextmanager
async def lifespan(_: FastAPI):
    load_models()
    if settings.auto_create_tables:  # local dev only; production runs `alembic upgrade heads`
        Base.metadata.create_all(engine)
    yield


app = FastAPI(title="Lakshya AI API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,  # the token travels in the Authorization header, not a cookie
    allow_methods=["*"],
    allow_headers=["*"],
)

include_all_routers(app)


@app.get("/health", tags=["meta"])
def health():
    """Used to warm the free Render instance before the daily job and demos."""
    return {"status": "ok"}
