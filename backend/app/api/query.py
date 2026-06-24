import json
import uuid
from typing import Optional, List

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.database import get_db
from app.models.models import QueryLog
from app.schemas.schemas import QueryRequest, QueryOut, RetrievedChunk, AgentStep, GraphNode
from app.agents.rag_orchestrator import RAGOrchestrator

router = APIRouter(prefix="/query", tags=["query"])


@router.post("/", response_model=QueryOut)
async def query(request: QueryRequest, db: AsyncSession = Depends(get_db)):
    """
    Run the full advanced RAG pipeline and return answer + debug trace.
    """
    orchestrator = RAGOrchestrator(db)

    state = await orchestrator.run(
        query=request.query,
        document_ids=request.document_ids,
        top_k=request.top_k,
    )

    if not state.get("answer"):
        raise HTTPException(500, "Failed to generate answer")

    # Persist query log for history
    query_id = uuid.uuid4()
    log = QueryLog(
        id=query_id,
        query=request.query,
        answer=state["answer"],
        techniques_used=state["techniques_used"],
        agent_trace=state["agent_steps"],
        retrieved_chunks=[
            {k: v for k, v in c.items() if k != "embedding"}
            for c in state["final_chunks"]
        ],
        rerank_details=state["rerank_details"],
        graph_trace=state["graph_trace"],
        timings=state["timings"],
        confidence_score=state["confidence_score"],
    )
    db.add(log)
    await db.commit()

    # Map to response schema
    sources = [
        RetrievedChunk(
            chunk_id=c["chunk_id"],
            document_id=c["document_id"],
            filename=c["filename"],
            content=c["content"],
            page_number=c.get("page_number"),
            vector_score=c.get("vector_score"),
            bm25_score=c.get("bm25_score"),
            rrf_score=c.get("rrf_score"),
            rerank_score=c.get("rerank_score"),
            rank_before_rerank=c.get("rank_before_rerank"),
            rank_after_rerank=c.get("rank_after_rerank"),
        )
        for c in state["final_chunks"]
    ]

    agent_steps = [
        AgentStep(
            step=s["step"],
            action=s["action"],
            reasoning=s["reasoning"],
            result_summary=s["result_summary"],
            technique=s["technique"],
        )
        for s in state["agent_steps"]
    ]

    graph_nodes = [
        GraphNode(
            entity_id=n["entity_id"],
            name=n["name"],
            entity_type=n["entity_type"],
            relation=n.get("relation"),
            depth=n.get("depth", 0),
        )
        for n in state["graph_trace"]
    ]

    return QueryOut(
        query_id=str(query_id),
        query=request.query,
        answer=state["answer"],
        sources=sources,
        techniques_used=state["techniques_used"],
        agent_trace=agent_steps,
        graph_trace=graph_nodes,
        rerank_details=state["rerank_details"],
        timings=state["timings"],
        confidence_score=state["confidence_score"],
        expanded_queries=state["expanded_queries"],
        hypothetical_answer=state["hypothetical_answer"],
    )


@router.websocket("/ws")
async def query_websocket(websocket: WebSocket, db: AsyncSession = Depends(get_db)):
    """
    WebSocket endpoint for real-time query progress.
    Client sends: {"query": "...", "document_ids": [...]}
    Server streams: agent steps as they happen, then final answer.
    """
    await websocket.accept()

    try:
        data = await websocket.receive_json()
        query_text = data.get("query", "")
        document_ids = data.get("document_ids")

        await websocket.send_json({
            "type": "start",
            "message": "Starting advanced RAG pipeline...",
        })

        orchestrator = RAGOrchestrator(db)
        state = await orchestrator.run(
            query=query_text,
            document_ids=document_ids,
        )

        # Stream agent steps
        for step in state.get("agent_steps", []):
            await websocket.send_json({"type": "agent_step", "data": step})

        # Send final result
        await websocket.send_json({
            "type": "complete",
            "data": {
                "answer": state["answer"],
                "techniques_used": state["techniques_used"],
                "confidence_score": state["confidence_score"],
                "timings": state["timings"],
                "sources": [
                    {k: v for k, v in c.items() if k != "embedding"}
                    for c in state["final_chunks"]
                ],
                "graph_trace": state["graph_trace"],
                "rerank_details": state["rerank_details"],
                "expanded_queries": state["expanded_queries"],
            },
        })

    except WebSocketDisconnect:
        pass
    except Exception as e:
        await websocket.send_json({"type": "error", "message": str(e)})


@router.get("/history")
async def get_history(limit: int = 20, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(QueryLog).order_by(QueryLog.created_at.desc()).limit(limit)
    )
    logs = result.scalars().all()
    return [
        {
            "id": str(log.id),
            "query": log.query,
            "answer_preview": (log.answer or "")[:200],
            "techniques_used": log.techniques_used,
            "confidence_score": log.confidence_score,
            "created_at": log.created_at.isoformat(),
        }
        for log in logs
    ]