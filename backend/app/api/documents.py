import asyncio
import uuid
from pathlib import Path
from typing import Optional

import aiofiles
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.models.models import Document, Chunk
from app.schemas.schemas import DocumentOut, DocumentListOut, IngestionProgress
from app.services.ingestion.pdf_ingestor import PDFIngestionService
from app.services.graph.graph_rag import GraphRAGService

import json

router = APIRouter(prefix="/documents", tags=["documents"])

UPLOAD_DIR = Path("/tmp/ai_brain_uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    strategy: str = Form(default="semantic"),
    db: AsyncSession = Depends(get_db),
):
    """
    Upload a PDF and stream ingestion progress back as Server-Sent Events.
    strategy: 'semantic' | 'fixed' | 'sentence_window'
    """
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Only PDF files are supported")

    # Save file
    doc_id = uuid.uuid4()
    file_path = UPLOAD_DIR / f"{doc_id}.pdf"

    content = await file.read()
    async with aiofiles.open(file_path, "wb") as f:
        await f.write(content)

    # Create document record
    document = Document(
        id=doc_id,
        filename=file.filename,
        file_size=len(content),
        status="processing",
    )
    db.add(document)
    await db.commit()

    async def progress_stream():
        ingestor = PDFIngestionService()
        graph_service = GraphRAGService()

        try:
            # Phase 1: PDF → chunks → embeddings
            async for progress in ingestor.ingest(file_path, doc_id, db, strategy):
                data = json.dumps(progress.model_dump())
                yield f"data: {data}\n\n"
                await asyncio.sleep(0)

            # Phase 2: Graph extraction (runs after chunks are saved)
            yield f"data: {json.dumps({'document_id': str(doc_id), 'stage': 'graph_extraction', 'progress': 90, 'message': 'Extracting entities for Graph RAG...'})}\n\n"

            chunks_result = await db.execute(
                select(Chunk).where(Chunk.document_id == doc_id)
            )
            chunks = chunks_result.scalars().all()
            entity_count, edge_count = await graph_service.extract_and_store(doc_id, chunks, db)

            final = {
                "document_id": str(doc_id),
                "stage": "complete",
                "progress": 100,
                "message": f"Complete! {len(chunks)} chunks, {entity_count} entities, {edge_count} relations",
                "chunk_count": len(chunks),
                "entity_count": entity_count,
            }
            yield f"data: {json.dumps(final)}\n\n"

        except Exception as e:
            from sqlalchemy import update
            await db.execute(
                update(Document).where(Document.id == doc_id).values(status="failed")
            )
            await db.commit()
            error = {"document_id": str(doc_id), "stage": "error", "progress": 0, "message": str(e)}
            yield f"data: {json.dumps(error)}\n\n"
        finally:
            # Clean up temp file
            if file_path.exists():
                file_path.unlink()

    return StreamingResponse(
        progress_stream(),
        media_type="text/event-stream",
        headers={
            "X-Document-ID": str(doc_id),
            "Cache-Control": "no-cache",
        },
    )


@router.get("/", response_model=DocumentListOut)
async def list_documents(db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Document).order_by(Document.created_at.desc())
    )
    documents = result.scalars().all()

    docs_out = []
    for doc in documents:
        chunk_count_result = await db.execute(
            select(func.count(Chunk.id)).where(Chunk.document_id == doc.id)
        )
        chunk_count = chunk_count_result.scalar() or 0
        doc_dict = DocumentOut.model_validate(doc).model_dump()
        doc_dict["chunk_count"] = chunk_count
        docs_out.append(DocumentOut(**doc_dict))

    return DocumentListOut(documents=docs_out, total=len(docs_out))


@router.delete("/{document_id}")
async def delete_document(document_id: uuid.UUID, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Document).where(Document.id == document_id))
    doc = result.scalar_one_or_none()
    if not doc:
        raise HTTPException(404, "Document not found")
    await db.delete(doc)
    await db.commit()
    return {"deleted": str(document_id)}