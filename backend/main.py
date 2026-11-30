from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.auth import router as auth_router
from backend.api.emails import router as emails_router
from backend.api.tasks import router as tasks_router
from backend.core.config import get_settings
from backend.db.session import init_db
from backend.tasks.email_worker import GmailWorker

logger = logging.getLogger(__name__)
settings = get_settings()

_worker = GmailWorker()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    _worker.start()
    logger.info("Application startup complete.")
    yield
    await _worker.stop()
    logger.info("Application shutdown complete.")


app = FastAPI(
    title="Agentic AI Executive Email Assistant",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(
        {
            settings.frontend_url,
            "http://localhost:3000",
            "http://localhost:3001",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:3001",
        }
    ),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(emails_router)
app.include_router(tasks_router)


@app.get("/health")
async def health_check():
    return {"status": "healthy", "version": "0.1.0"}
