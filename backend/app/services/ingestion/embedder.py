import httpx
from typing import List
from app.core.config import settings

OLLAMA_URL = "http://localhost:11434/api/embed"


class EmbeddingService:
    def __init__(self):
        self.model = settings.EMBEDDING_MODEL
        self.dimension = settings.EMBEDDING_DIMENSION

    async def embed_single(self, text: str) -> List[float]:
        text = text.replace("\n", " ").strip()[:8000]
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                OLLAMA_URL,
                headers={"Content-Type": "application/json"},
                json={"model": self.model, "input": text},
            )
            response.raise_for_status()
            return response.json()["embeddings"][0]

    async def embed_batch(self, texts: List[str], batch_size: int = 10) -> List[List[float]]:
        all_embeddings: List[List[float]] = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            async with httpx.AsyncClient(timeout=60) as client:
                response = await client.post(
                    OLLAMA_URL,
                    headers={"Content-Type": "application/json"},
                    json={"model": self.model, "input": batch},
                )
                response.raise_for_status()
                all_embeddings.extend(response.json()["embeddings"])
        return all_embeddings
