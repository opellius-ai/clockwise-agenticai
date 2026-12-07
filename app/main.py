"""
Clockwise FastAPI backend.

Entry point for uvicorn:
    uvicorn app.main:app --reload

All routes are mounted under /api to match the OpenAPI spec and the
frontend's generated API client.
"""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Redis
from upstash_redis import Redis

# Load .env from repo root before anything imports os.getenv.
_repo_root = Path(__file__).resolve().parent.parent
load_dotenv(_repo_root / ".env", override=False)

from app.api.routes import access, admin_access_keys, admin_access_requests, auth, brands, cart, concierge, health, newsletter, orders, products, sessions  # noqa: E402
from app.vectorstore.retrieval.simple_rag import load_vector_db, build_rag_chain  # noqa: E402
from app.guardrails import safeguard  # noqa: E402
from app.escalation import check as escalation  # noqa: E402

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing RAG pipeline...")
    # Redis
    app.state.redis = Redis(
        url=os.getenv("UPSTASH_REDIS_REST_URL"),
        token=os.getenv("UPSTASH_REDIS_REST_TOKEN"),
    )
    app.state.vector_db = load_vector_db()
    app.state.rag_chain, app.state.retriever, app.state.answer_chain = build_rag_chain(app.state.vector_db)
    logger.info("RAG pipeline ready.")
    yield
    logger.info("Shutting down.")
    await safeguard.aclose()
    await escalation.aclose()


# Off by default: the whole /api surface sits behind the application's access
# gate (any demo visitor who requests a key can reach it), which is
# not the same as "safe to publish a full map of every route" — enable only
# for local development.
_docs_enabled = os.getenv("ENABLE_API_DOCS", "false").strip().lower() in {"1", "true", "yes", "on"}

app = FastAPI(
    title="Clockwise API",
    version="0.1.0",
    description="Clockwise Luxury Watch eCommerce API",
    docs_url="/api/docs" if _docs_enabled else None,
    redoc_url="/api/redoc" if _docs_enabled else None,
    openapi_url="/api/openapi.json" if _docs_enabled else None,
    lifespan=lifespan,
)

# CORS — allow the Vite dev server and any configured frontend origins.
_raw_origins = os.getenv(
    "CORS_ALLOWED_ORIGINS",
    "https://localhost:5190,http://localhost:5190",
)
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount all routers under /api to match the OpenAPI spec.
_prefix = "/api"
app.include_router(health.router, prefix=_prefix)
app.include_router(products.router, prefix=_prefix)
app.include_router(brands.router, prefix=_prefix)
app.include_router(cart.router, prefix=_prefix)
app.include_router(orders.router, prefix=_prefix)
app.include_router(concierge.router, prefix=_prefix)
app.include_router(newsletter.router, prefix=_prefix)
app.include_router(sessions.router, prefix=_prefix)
app.include_router(auth.router, prefix=_prefix)
app.include_router(access.router, prefix=_prefix)
app.include_router(admin_access_keys.router, prefix=_prefix)
app.include_router(admin_access_requests.router, prefix=_prefix)

# Redis initialisation at startup
