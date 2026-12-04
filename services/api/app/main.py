"""PrivacyGuard AI FastAPI Backend Entrypoint (Member C Scope: C0-C8)."""
from __future__ import annotations

import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.core.config import settings
from app.core.database import init_db
from app.core.supabase_client import is_supabase_configured
from app.routers import auth, compliance, form_analyzer, fraud, letters, reports, simulation, tutor


@asynccontextmanager
async def lifespan(_app: FastAPI):
    await init_db()
    yield


app = FastAPI(
    title="PrivacyGuard AI — Product, Awareness & Compliance API",
    version="1.0.0",
    description="C0-C8: Design System API, RGPD/INPDP Letters, Reports & Evidence Dossier, Form Analyzer, Tutor RAG, Simulation UX, Fraud UX & Compliance.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list + ["chrome-extension://*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(letters.router)
app.include_router(reports.router)
app.include_router(form_analyzer.router)
app.include_router(tutor.router)
app.include_router(simulation.router)
app.include_router(fraud.router)
app.include_router(compliance.router)


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "privacyguard-api-c",
        "supabase_configured": is_supabase_configured(),
        "database_backend": "postgresql" if "postgresql" in settings.resolved_database_url else "sqlite_dev",
    }
