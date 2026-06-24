"""
Query Expansion: HyDE + Multi-Query

HyDE (Hypothetical Document Embeddings):
  Instead of embedding the short query ("what is attention mechanism"),
  we ask Claude to write a hypothetical answer paragraph, then embed THAT.
  A full answer paragraph lives closer in embedding space to real answer chunks
  than a short question does.

Multi-Query:
  Expand one question into 3 variants with different phrasings.
  Run all 3 searches, merge results. Catches documents the original query
  phrasing would miss.

Together they significantly boost recall — the most important metric in RAG.
"""

from typing import List, Tuple
import anthropic

from app.core.config import settings


class QueryExpansionService:
    def __init__(self):
        self.client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY)

    async def hyde(self, query: str) -> str:
        """
        Generate a Hypothetical Document Embedding.
        Returns a ~150-word paragraph that ANSWERS the query (even if fabricated).
        The embedding of this paragraph will be closer to real answer chunks.
        """
        import asyncio

        prompt = f"""Write a concise, factual paragraph (about 100-150 words) that directly answers this question. 
Write as if you are an expert explaining it in a technical document. 
Focus on specific facts, methods, and terminology that would appear in source documents.

Question: {query}

Paragraph:"""

        response = await asyncio.to_thread(
            self.client.messages.create,
            model="claude-sonnet-4-6",
            max_tokens=300,
            messages=[{"role": "user", "content": prompt}],
        )
        return response.content[0].text.strip()

    async def multi_query(self, query: str) -> List[str]:
        """
        Generate 3 alternative phrasings of the same question.
        Different phrasings retrieve different relevant chunks.
        """
        import asyncio

        prompt = f"""Generate exactly 3 alternative ways to ask this question. 
Each variant should use different vocabulary and angle but seek the same information.
Output only the 3 questions, one per line, no numbering or bullets.

Original question: {query}

3 alternatives:"""

        response = await asyncio.to_thread(
            self.client.messages.create,
            model="claude-sonnet-4-6",
            max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )

        lines = response.content[0].text.strip().split("\n")
        variants = [line.strip().lstrip("123.-) ") for line in lines if line.strip()]
        return variants[:3]  # Ensure max 3

    async def extract_entities(self, query: str) -> List[str]:
        """
        Extract named entities from query for Graph RAG seed nodes.
        Returns a list of entity names to use as graph traversal starting points.
        """
        import asyncio

        prompt = f"""Extract named entities (people, organizations, methods, concepts, products) from this question.
Output only the entity names, one per line. If none, output "none".

Question: {query}

Entities:"""

        response = await asyncio.to_thread(
            self.client.messages.create,
            model="claude-sonnet-4-6",
            max_tokens=100,
            messages=[{"role": "user", "content": prompt}],
        )

        lines = response.content[0].text.strip().split("\n")
        entities = [
            line.strip()
            for line in lines
            if line.strip() and line.strip().lower() != "none"
        ]
        return entities