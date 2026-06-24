from datetime import datetime
from typing import Optional, List, Dict, Any
from uuid import UUID
from pydantic import BaseModel, Field


# ── Document schemas ─────────────────────────────────────────────────────────

class DocumentOut(BaseModel):
    id: UUID
    filename: str
    title: Optional[str]
    file_size: int
    page_count: int
    status: str
    chunk_count: Optional[int] = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentListOut(BaseModel):
    documents: List[DocumentOut]
    total: int


# ── Chunk schemas ─────────────────────────────────────────────────────────────

class ChunkOut(BaseModel):
    id: UUID
    document_id: UUID
    content: str
    chunk_index: int
    page_number: Optional[int]
    char_count: int

    model_config = {"from_attributes": True}


# ── Query schemas ─────────────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=2000)
    document_ids: Optional[List[UUID]] = None  # None = search all docs
    techniques: Optional[List[str]] = None     # None = use all techniques
    top_k: int = Field(default=5, ge=1, le=20)


class RetrievedChunk(BaseModel):
    chunk_id: str
    document_id: str
    filename: str
    content: str
    page_number: Optional[int]
    vector_score: Optional[float] = None
    bm25_score: Optional[float] = None
    rrf_score: Optional[float] = None
    rerank_score: Optional[float] = None
    rank_before_rerank: Optional[int] = None
    rank_after_rerank: Optional[int] = None


class GraphNode(BaseModel):
    entity_id: str
    name: str
    entity_type: str
    relation: Optional[str] = None
    depth: int = 0


class AgentStep(BaseModel):
    step: int
    action: str
    reasoning: str
    result_summary: str
    technique: str


class QueryOut(BaseModel):
    query_id: str
    query: str
    answer: str
    sources: List[RetrievedChunk]
    techniques_used: List[str]
    agent_trace: List[AgentStep]
    graph_trace: List[GraphNode]
    rerank_details: Dict[str, Any]
    timings: Dict[str, float]
    confidence_score: float
    expanded_queries: Optional[List[str]] = None
    hypothetical_answer: Optional[str] = None


# ── Ingestion schemas ─────────────────────────────────────────────────────────

class IngestionProgress(BaseModel):
    document_id: str
    stage: str  # uploading | chunking | embedding | graph_extraction | ready
    progress: int  # 0-100
    message: str
    chunk_count: Optional[int] = None
    entity_count: Optional[int] = None