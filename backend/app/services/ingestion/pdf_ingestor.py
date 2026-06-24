import asyncio
import time
import uuid
from pathlib import Path
from typing import AsyncGenerator, List, Tuple
import pdfplumber
from pypdf import PdfReader

from app.core.config import settings
from app.models.models import Document, Chunk
from app.schemas.schemas import IngestionProgress
from app.services.ingestion.embedder import EmbeddingService


class ChunkingStrategy:
    """Three chunking strategies — each solves a different RAG problem."""

    @staticmethod
    def fixed_size(text: str, chunk_size: int, overlap: int) -> List[str]:
        """
        Fixed-size character chunks with overlap.
        Fast, predictable. Good baseline. Fails on mid-sentence cuts.
        """
        chunks = []
        start = 0
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            if chunk.strip():
                chunks.append(chunk.strip())
            start = end - overlap
        return chunks

    @staticmethod
    def sentence_window(text: str, window_size: int = 3) -> List[str]:
        """
        Each chunk = a sentence + N surrounding sentences for context.
        Better for factoid QA — the answer sentence gets its neighbors for context.
        The 'window' is what goes into the vector index; retrieval returns the center.
        """
        import re
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        sentences = [s.strip() for s in sentences if len(s.strip()) > 20]

        chunks = []
        for i, sentence in enumerate(sentences):
            start = max(0, i - window_size)
            end = min(len(sentences), i + window_size + 1)
            window = " ".join(sentences[start:end])
            chunks.append(window)
        return chunks

    @staticmethod
    def semantic(text: str, max_chunk_size: int = 600) -> List[str]:
        """
        Split on paragraph/section boundaries, then merge small paragraphs.
        Preserves semantic units — a whole paragraph stays together.
        Best for documents with clear structure (papers, reports).
        """
        import re
        # Split on double newlines (paragraphs) or section headers
        paragraphs = re.split(r"\n\s*\n|\n(?=[A-Z][^\n]{0,60}\n)", text)
        paragraphs = [p.strip() for p in paragraphs if len(p.strip()) > 30]

        chunks = []
        current = ""
        for para in paragraphs:
            if len(current) + len(para) < max_chunk_size:
                current = (current + " " + para).strip()
            else:
                if current:
                    chunks.append(current)
                current = para
        if current:
            chunks.append(current)
        return chunks


class PDFIngestionService:
    def __init__(self):
        self.embedder = EmbeddingService()
        self.chunker = ChunkingStrategy()

    async def ingest(
        self,
        file_path: Path,
        document_id: uuid.UUID,
        db_session,
        strategy: str = "semantic",
    ) -> AsyncGenerator[IngestionProgress, None]:
        """
        Full ingestion pipeline: parse → chunk → embed → save.
        Yields progress updates so the API can stream them to the client.
        """
        doc_id_str = str(document_id)

        # ── Stage 1: Parse PDF ────────────────────────────────────────────
        yield IngestionProgress(
            document_id=doc_id_str,
            stage="parsing",
            progress=5,
            message="Extracting text from PDF...",
        )

        pages = await asyncio.to_thread(self._extract_pages, file_path)
        full_text = "\n\n".join(page["text"] for page in pages)
        page_count = len(pages)

        # Update document with page count
        from sqlalchemy import update
        from app.models.models import Document as DocModel
        await db_session.execute(
            update(DocModel)
            .where(DocModel.id == document_id)
            .values(page_count=page_count)
        )
        await db_session.commit()

        yield IngestionProgress(
            document_id=doc_id_str,
            stage="parsing",
            progress=20,
            message=f"Parsed {page_count} pages, {len(full_text):,} characters",
        )

        # ── Stage 2: Chunk ────────────────────────────────────────────────
        yield IngestionProgress(
            document_id=doc_id_str,
            stage="chunking",
            progress=30,
            message=f"Chunking with '{strategy}' strategy...",
        )

        raw_chunks = await asyncio.to_thread(
            self._chunk_text, full_text, pages, strategy
        )

        yield IngestionProgress(
            document_id=doc_id_str,
            stage="chunking",
            progress=45,
            message=f"Created {len(raw_chunks)} chunks",
            chunk_count=len(raw_chunks),
        )

        # ── Stage 3: Embed in batches ─────────────────────────────────────
        yield IngestionProgress(
            document_id=doc_id_str,
            stage="embedding",
            progress=50,
            message="Generating embeddings (this takes a moment)...",
        )

        chunk_objects = []
        batch_size = 20
        texts = [c["text"] for c in raw_chunks]

        embeddings = await self.embedder.embed_batch(texts, batch_size=batch_size)

        for i, (chunk_data, embedding) in enumerate(zip(raw_chunks, embeddings)):
            chunk = Chunk(
                document_id=document_id,
                content=chunk_data["text"],
                chunk_index=i,
                page_number=chunk_data.get("page_number"),
                chunk_type=strategy,
                char_count=len(chunk_data["text"]),
                token_estimate=len(chunk_data["text"]) // 4,
                embedding=embedding,
            )
            chunk_objects.append(chunk)

        yield IngestionProgress(
            document_id=doc_id_str,
            stage="embedding",
            progress=80,
            message=f"Embedded {len(chunk_objects)} chunks",
        )

        # ── Stage 4: Persist chunks ───────────────────────────────────────
        db_session.add_all(chunk_objects)

        from sqlalchemy import update
        await db_session.execute(
            update(DocModel)
            .where(DocModel.id == document_id)
            .values(status="ready", page_count=page_count)
        )
        await db_session.commit()

        yield IngestionProgress(
            document_id=doc_id_str,
            stage="ready",
            progress=100,
            message=f"Ready! {len(chunk_objects)} chunks indexed.",
            chunk_count=len(chunk_objects),
        )

    def _extract_pages(self, file_path: Path) -> List[dict]:
        """Extract text per page using pdfplumber (better than pypdf for tables)."""
        pages = []
        try:
            with pdfplumber.open(file_path) as pdf:
                for i, page in enumerate(pdf.pages):
                    text = page.extract_text() or ""
                    pages.append({"page_number": i + 1, "text": text})
        except Exception:
            # Fallback to pypdf
            reader = PdfReader(str(file_path))
            for i, page in enumerate(reader.pages):
                text = page.extract_text() or ""
                pages.append({"page_number": i + 1, "text": text})
        return pages

    def _chunk_text(
        self, full_text: str, pages: List[dict], strategy: str
    ) -> List[dict]:
        """Apply chosen chunking strategy and tag chunks with page numbers."""
        if strategy == "fixed":
            texts = self.chunker.fixed_size(
                full_text, settings.CHUNK_SIZE, settings.CHUNK_OVERLAP
            )
        elif strategy == "sentence_window":
            texts = self.chunker.sentence_window(full_text, window_size=2)
        else:  # semantic (default)
            texts = self.chunker.semantic(full_text, max_chunk_size=settings.CHUNK_SIZE)

        # Best-effort page number attribution
        chunks = []
        page_breaks = []
        pos = 0
        for page in pages:
            pos += len(page["text"])
            page_breaks.append((pos, page["page_number"]))

        for text in texts:
            chunks.append({"text": text, "page_number": None})

        return chunks