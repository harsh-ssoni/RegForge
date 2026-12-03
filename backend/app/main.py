from fastapi import FastAPI
from pathlib import Path

from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.auth.oauth import router as oauth_router
from app.routes.user import router as user_router
from app.routes.auth import router as auth_router
from app.routes.webhooks import router as webhook_router 
from app.routes.github import router as github_router
from app.routes.project import router as projects_router
from app.routes.project_analysis import router as project_analysis_router
from app.routes.project_commits import router as project_commits_router
from app.routes.project_graph import router as project_graph_router
from app.routes.project_commit_analysis import router as project_commit_analysis_router
from app.routes.actions import router as actions_router
from app.routes.overview import router as overview_router
from app.routes.models import router as models_router
from app.routes.monitoring import router as monitoring_router
from app.routes.notifications import router as notifications_router
from app.routes.change_impact import router as change_impact_router
from app.routes.test_generation import router as test_generation_router
from app.observability import middleware as observability_middleware
from app.core.config import settings
from app.routes.documentation import (
    router as documentation_router,
    catalog_router as documentation_catalog_router,
)
import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

app = FastAPI(
    title="RegForge API",
    description="AI powered repository maintenance and DevOps automation platform.",
    version="1.0.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://localhost:5000",
        "http://localhost:5050",
        "http://127.0.0.1:5050",
        *[o.strip() for o in settings.CORS_EXTRA_ORIGINS.split(",") if o.strip()],
    ],
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(oauth_router)
app.include_router(user_router)
app.include_router(auth_router)
app.include_router(webhook_router)
app.include_router(github_router)
app.include_router(projects_router)
app.include_router(project_analysis_router)
app.include_router(project_commits_router)
app.include_router(project_graph_router)
app.include_router(project_commit_analysis_router)
app.include_router(documentation_router)
app.include_router(documentation_catalog_router)
app.include_router(actions_router)
app.include_router(overview_router)
app.include_router(models_router)
app.include_router(notifications_router)
app.include_router(monitoring_router)
app.include_router(change_impact_router)
app.include_router(test_generation_router)

observability_middleware.install(app)

# Public, non-sensitive assets (notification status badges).
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")

@app.on_event("startup")
def _warm_database_pool() -> None:
    """Open a few database connections in the background at startup.

    Each new connection to Supabase (Sydney) takes ~6 s; without warming, the
    first requests after a restart were slow enough (20 s+) to time out on
    the phone even though they succeeded.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from sqlalchemy import text

    from app.supabase_db.connection import engine

    def open_one() -> None:
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            logging.getLogger(__name__).warning("Database warm-up connection failed.")

    def warm() -> None:
        with ThreadPoolExecutor(max_workers=4) as pool:
            for _ in range(4):
                pool.submit(open_one)

    threading.Thread(target=warm, daemon=True, name="db-warmup").start()


@app.get("/")
async def root():
    return {
        "message":"Welcome to RegForge API",
        "version":"1.0.1",
        "status":"running",
        
    }

@app.get("/health",tags=["Health"])
async def health_check():
    return {
        "status":"healthy",
        "application":"RegForge",
    }
