"""
Re-Ranking with Cohere rerank-v3

Why re-rank?
  The first-stage retrieval (vector + BM25) optimizes for recall — get the right
  chunks in the top-50. But ranking quality at top-50 is noisy.
  
  A cross-encoder re-ranker sees BOTH the query AND each chunk together
  (unlike bi-encoders that embed them separately). This gives much better
  relevance judgement at the cost of latency.
  
  We re-rank top-50 → keep top-5. The debug panel shows rank changes —
  often dramatic (rank 35 jumps to rank 1).
"""

from typing import List, Optional
import cohere

from app.core.config import settings


class ReRankService:
    def __init__(self):
        self.client = cohere.Client(api_key=settings.COHERE_API_KEY)
        self.model = "rerank-english-v3.0"

    async def rerank(
        self,
        query: str,
        chunks: List[dict],
        top_k: int = 5,
    ) -> tuple[List[dict], dict]:
        """
        Re-rank chunks using Cohere's cross-encoder.
        
        Returns:
            (reranked_chunks, debug_info)
            debug_info shows rank before/after for each chunk
        """
        import asyncio

        if not chunks:
            return [], {}

        if not settings.COHERE_API_KEY:
            # Fallback: sort by RRF score if no Cohere key
            return chunks[:top_k], {"fallback": "no_cohere_key"}

        documents = [c["content"][:512] for c in chunks]  # Cohere 512 token limit

        # Store original rankings for debug panel
        original_ranks = {c["chunk_id"]: i + 1 for i, c in enumerate(chunks)}

        response = await asyncio.to_thread(
            self.client.rerank,
            model=self.model,
            query=query,
            documents=documents,
            top_n=top_k,
        )

        reranked = []
        debug_comparisons = []

        for new_rank, result in enumerate(response.results, start=1):
            chunk = chunks[result.index]
            old_rank = original_ranks[chunk["chunk_id"]]
            rank_change = old_rank - new_rank  # positive = moved up

            reranked.append({
                **chunk,
                "rerank_score": result.relevance_score,
                "rank_before_rerank": old_rank,
                "rank_after_rerank": new_rank,
                "rank_change": rank_change,
            })

            debug_comparisons.append({
                "chunk_id": chunk["chunk_id"],
                "content_preview": chunk["content"][:100] + "...",
                "rank_before": old_rank,
                "rank_after": new_rank,
                "rank_change": rank_change,
                "rerank_score": round(result.relevance_score, 4),
                "vector_score": chunk.get("vector_score"),
                "bm25_score": chunk.get("bm25_score"),
            })

        debug_info = {
            "total_candidates": len(chunks),
            "kept_after_rerank": top_k,
            "model": self.model,
            "comparisons": debug_comparisons,
            "biggest_jumps": sorted(
                debug_comparisons, key=lambda x: abs(x["rank_change"]), reverse=True
            )[:3],
        }

        return reranked, debug_info