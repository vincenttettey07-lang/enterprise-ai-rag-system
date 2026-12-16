from contextlib import asynccontextmanager
import os
import threading
from .rag.routes import router as knowledge_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from .database import engine
from . import models
from .auth.routes import router as auth_router
from .admin.routes import router as admin_router
from .employees.routes import router as employee_router
from .admin.document_routes import router as document_router
from .chat.routes import router as chat_router
from .rag.keyword_search import initialize_keyword_search
import logging
import time
from uuid import uuid4
from .logging_config import configure_logging
from .errors import handle_unexpected_exception
from fastapi.responses import JSONResponse

from .rag.vector_store import (
    get_chroma_client,
    get_collection
)
from .database import SessionLocal
from .rbac import seed_rbac
from .ai_client import LLM_PROVIDER, check_groq

@asynccontextmanager
async def lifespan(app: FastAPI):

    db = SessionLocal()
    try:
        seed_rbac(db)
    finally:
        db.close()

    # Initialize the SQLite full-text search index.
    initialize_keyword_search(engine)

    # Process uploaded documents inside this service.
    if os.getenv("RUN_WORKER", "true").lower() == "true":
        from .worker import run_worker
        threading.Thread(target=run_worker, daemon=True).start()

    yield

configure_logging()

logger = logging.getLogger("enterprise.http")

app = FastAPI(
    title="VinBase Knowledge Assistant",
    description = "An AI-powered internal company knowledge assistant.",
    version = "0.2.0",
    lifespan=lifespan
)
cors_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_exception_handler(
    Exception,
    handle_unexpected_exception
)
app.include_router(auth_router)
app.include_router(admin_router)
app.include_router(employee_router)
app.include_router(document_router)
app.include_router(knowledge_router)
app.include_router(chat_router)


@app.middleware("http")
async def request_monitoring(request, call_next):

    # Generate a unique ID for this incoming request.
    request_id = uuid4().hex

    request.state.request_id = request_id

    # Start measuring execution time.
    start_time = time.perf_counter()

    response = None
    status_code = 500

    try:

        response = await call_next(request)

        status_code = response.status_code

        return response

    except Exception:
        status_code = 500
        raise

    finally:

        duration_ms = (
            time.perf_counter() - start_time
        ) * 1000

        route = request.scope.get("route")

        route_template = getattr(
            route,
            "path",
            "unmatched"
        )

        logger.info(
            "http_request_completed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "route": route_template,
                "status_code": status_code,
                "duration_ms": round(
                    duration_ms,
                    2
                )
            }
        )

        if response is not None:

            response.headers["X-Request-ID"] = request_id


@app.get("/")
def home():
    return {
        "message": "VinBase Knowledge Assistant API is running!"

    }


@app.get("/health")
def health_check():

    with engine.connect() as connection:
        connection.execute(text("SELECT 1")) 

    return{
        "status":"healthy",
        "database": "connected"
    }

@app.get("/health/live")
def liveness_check():

    return {
        "status": "alive"
    }

@app.get("/health/ready")
def readiness_check():

    checks = {}

    # 1. Check SQLite.
    try:

        with engine.connect() as connection:

            connection.execute(
                text("SELECT 1")
            )

        checks["database"] = "healthy"

    except Exception:

        logger.exception(
            "Database readiness check failed."
        )

        checks["database"] = "unavailable"

    # 2. Check ChromaDB.
    try:

        client = get_chroma_client()

        client.heartbeat()

        collection = get_collection()

        checks["vector_store"] = "healthy"

        checks["indexed_vectors"] = (
            collection.count()
        )

    except Exception:

        logger.exception(
            "Vector store readiness check failed."
        )

        checks["vector_store"] = "unavailable"

    # 3. Check that the configured language model provider is ready.
    if LLM_PROVIDER == "groq":
        try:
            checks["llm"] = check_groq()
        except Exception:
            logger.exception("Groq readiness check failed.")
            checks["llm"] = {
                "status": "unavailable",
                "available_models": [],
                "missing_models": [],
            }

    # 4. Determine whether essential dependencies are available.
    ready = all(
        checks.get(name) == "healthy"
        for name in [
            "database",
            "vector_store"
        ]
    ) and (
        LLM_PROVIDER != "groq"
        or checks.get("llm", {}).get("status") == "healthy"
    )

    response_data = {
        "status": "ready" if ready else "not_ready",
        "checks": checks
    }

    return JSONResponse(
        status_code=200 if ready else 503,
        content=response_data
    )
