from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.database import init_db
from app.api import documents, query


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("🧠 AI Research Brain starting up...")
    await init_db()
    print("✓ Database initialized")
    yield
    print("🧠 Shutting down...")


app = FastAPI(
    title="AI Research Brain",
    description="Advanced RAG: Hybrid Search + HyDE + Re-ranking + Graph RAG + Agentic Orchestration",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router, prefix="/api")
app.include_router(query.router, prefix="/api")


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "AI Research Brain",
        "techniques": [
            "hybrid-search (vector + BM25 RRF)",
            "HyDE query expansion",
            "multi-query expansion",
            "cross-encoder re-ranking (Cohere)",
            "graph RAG (entity traversal)",
            "agentic orchestration (LangGraph)",
        ],
    }