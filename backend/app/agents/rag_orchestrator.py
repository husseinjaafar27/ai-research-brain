"""
Agentic RAG Orchestrator using LangGraph

The agent decides:
  1. Which techniques to apply (always hybrid, optionally HyDE/graph)
  2. Whether to loop and retry if confidence is low
  3. When it has enough context to answer

State machine:
  START → expand_query → hybrid_search → [graph_search?] → rerank → evaluate_confidence
       ↑_______________________________________________________↓ (if low confidence)
  
This is what separates "advanced RAG" from basic RAG — the system is adaptive.
"""

import asyncio
import time
import uuid
from typing import TypedDict, List, Optional, Annotated
import operator

from langchain_anthropic import ChatAnthropic
from langgraph.graph import StateGraph, END
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.services.retrieval.hybrid_search import HybridSearchService
from app.services.retrieval.query_expansion import QueryExpansionService
from app.services.retrieval.reranker import ReRankService
from app.services.graph.graph_rag import GraphRAGService
from app.services.ingestion.embedder import EmbeddingService


# ── Agent State ───────────────────────────────────────────────────────────────

class RAGState(TypedDict):
    # Input
    query: str
    document_ids: Optional[List[str]]
    top_k: int

    # Expansion results
    hypothetical_answer: Optional[str]
    expanded_queries: List[str]
    query_entities: List[str]

    # Retrieved chunks
    candidates: List[dict]
    reranked_chunks: List[dict]
    graph_chunks: List[dict]
    final_chunks: List[dict]

    # Debug trace
    agent_steps: Annotated[List[dict], operator.add]
    rerank_details: dict
    graph_trace: List[dict]
    techniques_used: List[str]
    timings: dict

    # Output
    answer: Optional[str]
    confidence_score: float
    loop_count: int


# ── Agent Nodes ───────────────────────────────────────────────────────────────

class RAGOrchestrator:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.embedder = EmbeddingService()
        self.hybrid = HybridSearchService()
        self.expander = QueryExpansionService()
        self.reranker = ReRankService()
        self.graph_rag = GraphRAGService()
        self.llm = ChatAnthropic(
            model="claude-sonnet-4-6",
            api_key=settings.ANTHROPIC_API_KEY,
            max_tokens=2000,
        )
        self.graph = self._build_graph()

    def _build_graph(self) -> StateGraph:
        builder = StateGraph(RAGState)

        builder.add_node("expand_query", self._expand_query)
        builder.add_node("hybrid_search", self._hybrid_search)
        builder.add_node("graph_search", self._graph_search)
        builder.add_node("rerank", self._rerank)
        builder.add_node("evaluate_confidence", self._evaluate_confidence)
        builder.add_node("generate_answer", self._generate_answer)

        builder.set_entry_point("expand_query")
        builder.add_edge("expand_query", "hybrid_search")
        builder.add_edge("hybrid_search", "graph_search")
        builder.add_edge("graph_search", "rerank")
        builder.add_edge("rerank", "evaluate_confidence")

        # Conditional: loop if low confidence (max 2 loops)
        builder.add_conditional_edges(
            "evaluate_confidence",
            self._should_continue,
            {
                "generate": "generate_answer",
                "retry": "hybrid_search",
            },
        )
        builder.add_edge("generate_answer", END)

        return builder.compile()

    async def run(self, query: str, document_ids=None, top_k: int = 5) -> dict:
        """Run the full agentic RAG pipeline."""
        initial_state: RAGState = {
            "query": query,
            "document_ids": [str(d) for d in document_ids] if document_ids else None,
            "top_k": top_k,
            "hypothetical_answer": None,
            "expanded_queries": [],
            "query_entities": [],
            "candidates": [],
            "reranked_chunks": [],
            "graph_chunks": [],
            "final_chunks": [],
            "agent_steps": [],
            "rerank_details": {},
            "graph_trace": [],
            "techniques_used": [],
            "timings": {},
            "answer": None,
            "confidence_score": 0.0,
            "loop_count": 0,
        }

        final_state = await self.graph.ainvoke(initial_state)
        return final_state

    # ── Node implementations ──────────────────────────────────────────────────

    async def _expand_query(self, state: RAGState) -> dict:
        t0 = time.time()
        query = state["query"]

        # Run HyDE and multi-query in parallel
        hyde_task = asyncio.create_task(self.expander.hyde(query))
        multi_task = asyncio.create_task(self.expander.multi_query(query))
        entities_task = asyncio.create_task(self.expander.extract_entities(query))

        hypothetical, variants, entities = await asyncio.gather(
            hyde_task, multi_task, entities_task
        )

        elapsed = time.time() - t0
        return {
            "hypothetical_answer": hypothetical,
            "expanded_queries": variants,
            "query_entities": entities,
            "techniques_used": state["techniques_used"] + ["HyDE", "multi-query"],
            "timings": {**state["timings"], "query_expansion": round(elapsed, 3)},
            "agent_steps": [{
                "step": 1,
                "action": "query_expansion",
                "technique": "HyDE + multi-query",
                "reasoning": f"Expanded query into HyDE paragraph + {len(variants)} variants to boost recall",
                "result_summary": f"Generated hypothetical answer ({len(hypothetical)} chars) and {len(variants)} query variants",
            }],
        }

    async def _hybrid_search(self, state: RAGState) -> dict:
        t0 = time.time()
        query = state["query"]
        loop = state["loop_count"]

        # On retry loops, use a broader/different query
        if loop > 0:
            active_query = state["expanded_queries"][min(loop - 1, len(state["expanded_queries"]) - 1)] if state["expanded_queries"] else query
        else:
            active_query = query

        # Embed: use HyDE embedding for first pass, raw query for retries
        if loop == 0 and state["hypothetical_answer"]:
            embed_text = state["hypothetical_answer"]
            embed_note = "HyDE embedding"
        else:
            embed_text = active_query
            embed_note = "direct query embedding"

        embedding = await self.embedder.embed_single(embed_text)

        # Also run searches for expanded query variants
        all_candidates = await self.hybrid.search(
            query_embedding=embedding,
            query_text=active_query,
            db=self.db,
            document_ids=state["document_ids"],
            top_k=settings.TOP_K_RETRIEVAL,
        )

        # Deduplicate with existing candidates on retry
        existing_ids = {c["chunk_id"] for c in state["candidates"]}
        new_candidates = [c for c in all_candidates if c["chunk_id"] not in existing_ids]
        merged = state["candidates"] + new_candidates

        elapsed = time.time() - t0
        return {
            "candidates": merged,
            "techniques_used": list(set(state["techniques_used"] + ["hybrid-search"])),
            "timings": {**state["timings"], f"hybrid_search_loop{loop}": round(elapsed, 3)},
            "agent_steps": [{
                "step": 2 + loop * 3,
                "action": "hybrid_search",
                "technique": "hybrid search (vector + BM25 RRF)",
                "reasoning": f"Loop {loop}: searching with {embed_note} via RRF fusion",
                "result_summary": f"Retrieved {len(all_candidates)} candidates ({len(new_candidates)} new), total pool: {len(merged)}",
            }],
        }

    async def _graph_search(self, state: RAGState) -> dict:
        t0 = time.time()
        entities = state["query_entities"]

        if not entities:
            return {
                "agent_steps": [{
                    "step": 3,
                    "action": "graph_search",
                    "technique": "graph RAG",
                    "reasoning": "No named entities found in query — skipping graph traversal",
                    "result_summary": "Skipped",
                }],
            }

        graph_nodes = await self.graph_rag.traverse(entities, self.db, max_depth=2)

        # Collect chunk IDs from graph nodes to add to candidate pool
        graph_chunk_ids = set()
        for node in graph_nodes:
            for cid in node.get("chunk_ids", []):
                graph_chunk_ids.add(cid)

        # Fetch those chunks from DB if not already in candidates
        graph_chunks = []
        if graph_chunk_ids:
            existing_ids = {c["chunk_id"] for c in state["candidates"]}
            missing_ids = graph_chunk_ids - existing_ids
            if missing_ids:
                from sqlalchemy import text
                id_list = ", ".join(f"'{cid}'" for cid in missing_ids)
                result = await self.db.execute(
                    text(f"""
                        SELECT c.id::text AS chunk_id, c.document_id::text,
                               c.content, c.page_number, d.filename
                        FROM chunks c JOIN documents d ON d.id = c.document_id
                        WHERE c.id::text IN ({id_list})
                    """)
                )
                for row in result.mappings().all():
                    graph_chunks.append({
                        "chunk_id": row["chunk_id"],
                        "document_id": row["document_id"],
                        "filename": row["filename"],
                        "content": row["content"],
                        "page_number": row["page_number"],
                        "vector_score": None,
                        "bm25_score": None,
                        "rrf_score": 0.05,  # Small boost for graph-sourced chunks
                        "source": "graph",
                    })

        elapsed = time.time() - t0
        all_candidates = state["candidates"] + graph_chunks

        return {
            "candidates": all_candidates,
            "graph_chunks": graph_chunks,
            "graph_trace": graph_nodes,
            "techniques_used": list(set(state["techniques_used"] + (["graph-RAG"] if graph_nodes else []))),
            "timings": {**state["timings"], "graph_search": round(elapsed, 3)},
            "agent_steps": [{
                "step": 3,
                "action": "graph_search",
                "technique": "graph RAG",
                "reasoning": f"Traversing entity graph for: {', '.join(entities)}",
                "result_summary": f"Found {len(graph_nodes)} entity nodes, added {len(graph_chunks)} graph-sourced chunks",
            }],
        }

    async def _rerank(self, state: RAGState) -> dict:
        t0 = time.time()
        candidates = state["candidates"]
        # Deduplicate
        seen = set()
        unique = []
        for c in candidates:
            if c["chunk_id"] not in seen:
                seen.add(c["chunk_id"])
                unique.append(c)

        reranked, debug_info = await self.reranker.rerank(
            query=state["query"],
            chunks=unique,
            top_k=settings.TOP_K_RERANK,
        )

        elapsed = time.time() - t0
        return {
            "reranked_chunks": reranked,
            "rerank_details": debug_info,
            "techniques_used": list(set(state["techniques_used"] + ["re-ranking"])),
            "timings": {**state["timings"], "rerank": round(elapsed, 3)},
            "agent_steps": [{
                "step": 4,
                "action": "rerank",
                "technique": "cross-encoder re-ranking (Cohere)",
                "reasoning": f"Re-scoring {len(unique)} candidates to find the most relevant {settings.TOP_K_RERANK}",
                "result_summary": f"Kept top {len(reranked)} chunks. Biggest jump: rank {debug_info.get('biggest_jumps', [{}])[0].get('rank_before', '?')} → {debug_info.get('biggest_jumps', [{}])[0].get('rank_after', '?')}",
            }],
        }

    async def _evaluate_confidence(self, state: RAGState) -> dict:
        """Quick heuristic confidence check before generating."""
        chunks = state["reranked_chunks"]
        if not chunks:
            score = 0.1
        else:
            top_score = chunks[0].get("rerank_score", chunks[0].get("rrf_score", 0))
            score = min(float(top_score) * 1.5, 1.0) if top_score else 0.4

        return {
            "confidence_score": round(score, 3),
            "final_chunks": chunks,
            "loop_count": state["loop_count"] + 1,
        }

    def _should_continue(self, state: RAGState) -> str:
        """Route: retry search or proceed to answer generation."""
        if (
            state["confidence_score"] < settings.CONFIDENCE_THRESHOLD
            and state["loop_count"] < 2
            and state["expanded_queries"]
        ):
            return "retry"
        return "generate"

    async def _generate_answer(self, state: RAGState) -> dict:
        t0 = time.time()
        chunks = state["final_chunks"]

        if not chunks:
            return {
                "answer": "I couldn't find relevant information in the uploaded documents to answer this question.",
                "timings": {**state["timings"], "generation": 0},
            }

        # Build context with citation markers
        context_parts = []
        for i, chunk in enumerate(chunks, 1):
            context_parts.append(
                f"[Source {i}: {chunk['filename']}, p.{chunk.get('page_number', '?')}]\n{chunk['content']}"
            )
        context = "\n\n---\n\n".join(context_parts)

        prompt = f"""You are answering a question based ONLY on the provided sources.

Sources:
{context}

Question: {state['query']}

Instructions:
- Answer based only on the sources above
- Cite sources inline as [Source N]
- If sources don't contain the answer, say so clearly
- Be concise but complete

Answer:"""

        response = await asyncio.to_thread(
            lambda: self.llm.invoke(prompt)
        )

        elapsed = time.time() - t0
        return {
            "answer": response.content,
            "timings": {**state["timings"], "generation": round(elapsed, 3)},
            "agent_steps": [{
                "step": 5,
                "action": "generate_answer",
                "technique": "Claude claude-sonnet-4-6",
                "reasoning": f"Generating answer from {len(chunks)} re-ranked chunks with citations",
                "result_summary": f"Answer generated ({len(response.content)} chars)",
            }],
        }