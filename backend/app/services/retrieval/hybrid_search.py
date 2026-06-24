"""
Hybrid Search = Dense (vector) + Sparse (BM25 keyword) search.

Why both?
  • Vector search finds semantically similar content but misses exact terms
    (searching "BERT" might miss a chunk that spells it out as an acronym)
  • BM25 finds exact keyword matches but misses paraphrase/synonyms
  • RRF fusion: rank(1/(k + r_vector) + 1/(k + r_bm25)) gives you both

Reciprocal Rank Fusion (RRF) is the standard way to merge ranked lists.
k=60 is the standard constant — dampens rank differences at the top.
"""

from typing import List, Optional
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text

from app.core.config import settings


RRF_K = 60  # Standard RRF constant


class HybridSearchService:
    async def search(
        self,
        query_embedding: List[float],
        query_text: str,
        db: AsyncSession,
        document_ids: Optional[List[UUID]] = None,
        top_k: int = 50,
    ) -> List[dict]:
        """
        Run vector + BM25 search in parallel, fuse with RRF.
        Returns top_k chunks with individual and combined scores.
        """
        vector_results = await self._vector_search(
            query_embedding, db, document_ids, top_k=top_k
        )
        bm25_results = await self._bm25_search(
            query_text, db, document_ids, top_k=top_k
        )

        return self._reciprocal_rank_fusion(vector_results, bm25_results, top_k=top_k)

    async def _vector_search(
        self,
        embedding: List[float],
        db: AsyncSession,
        document_ids: Optional[List[UUID]],
        top_k: int,
    ) -> List[dict]:
        """Cosine similarity search using pgvector <=> operator."""
        embedding_str = "[" + ",".join(str(x) for x in embedding) + "]"

        doc_filter = ""
        params: dict = {"embedding": embedding_str, "top_k": top_k}
        if document_ids:
            doc_filter = "AND c.document_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(d) for d in document_ids]

        sql = text(f"""
            SELECT
                c.id::text AS chunk_id,
                c.document_id::text,
                c.content,
                c.page_number,
                d.filename,
                1 - (c.embedding <=> CAST(:embedding AS vector)) AS vector_score
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE c.embedding IS NOT NULL
            {doc_filter}
            ORDER BY c.embedding <=> CAST(:embedding AS vector)
            LIMIT :top_k
        """)

        result = await db.execute(sql, params)
        rows = result.mappings().all()

        return [
            {
                "chunk_id": row["chunk_id"],
                "document_id": row["document_id"],
                "filename": row["filename"],
                "content": row["content"],
                "page_number": row["page_number"],
                "vector_score": float(row["vector_score"]),
                "bm25_score": None,
                "source": "vector",
            }
            for row in rows
        ]

    async def _bm25_search(
        self,
        query_text: str,
        db: AsyncSession,
        document_ids: Optional[List[UUID]],
        top_k: int,
    ) -> List[dict]:
        """
        PostgreSQL full-text search using tsvector/tsquery.
        ts_rank approximates BM25 — not exactly BM25 but the best we get
        without a separate search engine (Elasticsearch, Typesense, etc.)
        """
        doc_filter = ""
        params: dict = {"query": query_text, "top_k": top_k}
        if document_ids:
            doc_filter = "AND c.document_id = ANY(:doc_ids)"
            params["doc_ids"] = [str(d) for d in document_ids]

        sql = text(f"""
            SELECT
                c.id::text AS chunk_id,
                c.document_id::text,
                c.content,
                c.page_number,
                d.filename,
                ts_rank_cd(
                    to_tsvector('english', c.content),
                    plainto_tsquery('english', :query),
                    32
                ) AS bm25_score
            FROM chunks c
            JOIN documents d ON d.id = c.document_id
            WHERE to_tsvector('english', c.content) @@ plainto_tsquery('english', :query)
            {doc_filter}
            ORDER BY bm25_score DESC
            LIMIT :top_k
        """)

        result = await db.execute(sql, params)
        rows = result.mappings().all()

        return [
            {
                "chunk_id": row["chunk_id"],
                "document_id": row["document_id"],
                "filename": row["filename"],
                "content": row["content"],
                "page_number": row["page_number"],
                "vector_score": None,
                "bm25_score": float(row["bm25_score"]),
                "source": "bm25",
            }
            for row in rows
        ]

    def _reciprocal_rank_fusion(
        self,
        vector_results: List[dict],
        bm25_results: List[dict],
        top_k: int,
    ) -> List[dict]:
        """
        Merge two ranked lists using Reciprocal Rank Fusion.
        RRF score = Σ 1/(k + rank_i)  for each list the doc appears in.
        k=60 is the standard constant from the original RRF paper.
        """
        scores: dict = {}
        chunk_data: dict = {}

        for rank, result in enumerate(vector_results, start=1):
            cid = result["chunk_id"]
            scores[cid] = scores.get(cid, 0) + 1 / (RRF_K + rank)
            chunk_data[cid] = {**result, "rank_vector": rank}

        for rank, result in enumerate(bm25_results, start=1):
            cid = result["chunk_id"]
            scores[cid] = scores.get(cid, 0) + 1 / (RRF_K + rank)
            if cid in chunk_data:
                chunk_data[cid]["bm25_score"] = result["bm25_score"]
                chunk_data[cid]["rank_bm25"] = rank
            else:
                chunk_data[cid] = {**result, "rank_bm25": rank}

        # Sort by RRF score, take top_k
        ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)[:top_k]

        fused = []
        for rank, (chunk_id, rrf_score) in enumerate(ranked, start=1):
            data = chunk_data[chunk_id]
            fused.append({
                **data,
                "rrf_score": round(rrf_score, 6),
                "rrf_rank": rank,
                "vector_score": data.get("vector_score"),
                "bm25_score": data.get("bm25_score"),
            })

        return fused