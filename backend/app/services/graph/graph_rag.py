"""
Graph RAG — Phase 2 of ingestion.

After chunks are embedded, we extract named entities and relationships
using spaCy, store them as nodes/edges, and build a NetworkX graph in memory
for fast multi-hop traversal at query time.

Why Graph RAG?
  Vector search finds semantically similar chunks. But some questions need
  multi-hop reasoning: "What method did the team that invented BERT use for
  pre-training?" — BERT → Google → masked language modeling.
  A graph traversal answers this naturally.
"""

import asyncio
import uuid
from typing import List, Tuple, Dict, Optional
from collections import defaultdict

import networkx as nx
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.models import Entity, GraphEdge, Chunk
from app.services.ingestion.embedder import EmbeddingService


# Module-level graph cache (rebuilt on startup, updated on ingest)
_graph_cache: Dict[str, nx.DiGraph] = {}


class GraphRAGService:
    def __init__(self):
        self.embedder = EmbeddingService()
        self._nlp = None  # Lazy-load spaCy

    def _get_nlp(self):
        if self._nlp is None:
            try:
                import spacy
                self._nlp = spacy.load("en_core_web_sm")
            except OSError:
                # Model not downloaded yet — return None and skip graph extraction
                print("⚠ spaCy model not found. Run: python -m spacy download en_core_web_sm")
                self._nlp = False
        return self._nlp if self._nlp else None

    async def extract_and_store(
        self,
        document_id: uuid.UUID,
        chunks: List[Chunk],
        db: AsyncSession,
    ) -> Tuple[int, int]:
        """
        Extract entities and relationships from all chunks in a document.
        Returns (entity_count, edge_count).
        """
        nlp = self._get_nlp()
        if nlp is None:
            return 0, 0

        # ── Extract entities per chunk ────────────────────────────────────
        entity_map: Dict[str, dict] = {}  # name → entity info
        relations: List[dict] = []

        for chunk in chunks:
            doc = await asyncio.to_thread(nlp, chunk.content[:5000])
            chunk_entities = []

            for ent in doc.ents:
                if ent.label_ in {"PERSON", "ORG", "GPE", "PRODUCT", "WORK_OF_ART", "EVENT"}:
                    name_key = ent.text.lower().strip()
                    if name_key not in entity_map:
                        entity_map[name_key] = {
                            "name": ent.text,
                            "entity_type": ent.label_,
                            "chunk_ids": [],
                        }
                    entity_map[name_key]["chunk_ids"].append(str(chunk.id))
                    chunk_entities.append(name_key)

            # Simple co-occurrence relations (entities in the same sentence)
            for sent in doc.sents:
                sent_ents = [
                    e.text.lower().strip()
                    for e in sent.ents
                    if e.label_ in {"PERSON", "ORG", "GPE", "PRODUCT"}
                ]
                for i, src in enumerate(sent_ents):
                    for tgt in sent_ents[i + 1 :]:
                        if src != tgt and src in entity_map and tgt in entity_map:
                            relations.append({
                                "source": src,
                                "target": tgt,
                                "relation": "co-occurs-with",
                                "chunk_id": chunk.id,
                            })

        if not entity_map:
            return 0, 0

        # ── Embed entity names ────────────────────────────────────────────
        names = [info["name"] for info in entity_map.values()]
        embeddings = await self.embedder.embed_batch(names, batch_size=20)

        # ── Persist entities ──────────────────────────────────────────────
        entity_db_map: Dict[str, Entity] = {}
        for (name_key, info), embedding in zip(entity_map.items(), embeddings):
            entity = Entity(
                document_id=document_id,
                name=info["name"],
                entity_type=info["entity_type"],
                embedding=embedding,
                chunk_ids=info["chunk_ids"],
            )
            db.add(entity)
            entity_db_map[name_key] = entity

        await db.flush()  # Get IDs without committing

        # ── Persist edges ─────────────────────────────────────────────────
        edge_count = 0
        seen_pairs = set()
        for rel in relations:
            pair = (rel["source"], rel["target"])
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)

            src_entity = entity_db_map.get(rel["source"])
            tgt_entity = entity_db_map.get(rel["target"])
            if src_entity and tgt_entity:
                edge = GraphEdge(
                    source_entity_id=src_entity.id,
                    target_entity_id=tgt_entity.id,
                    relation_type=rel["relation"],
                    chunk_id=rel["chunk_id"],
                )
                db.add(edge)
                edge_count += 1

        await db.commit()

        # ── Update in-memory graph cache ──────────────────────────────────
        doc_id_str = str(document_id)
        G = _graph_cache.get(doc_id_str, nx.DiGraph())
        for name_key, entity in entity_db_map.items():
            G.add_node(
                str(entity.id),
                name=entity.name,
                entity_type=entity.entity_type,
                chunk_ids=entity.chunk_ids,
            )
        for rel in relations:
            src = entity_db_map.get(rel["source"])
            tgt = entity_db_map.get(rel["target"])
            if src and tgt:
                G.add_edge(
                    str(src.id),
                    str(tgt.id),
                    relation=rel["relation"],
                )
        _graph_cache[doc_id_str] = G

        return len(entity_map), edge_count

    async def traverse(
        self,
        query_entities: List[str],
        db: AsyncSession,
        max_depth: int = 2,
        max_nodes: int = 15,
    ) -> List[dict]:
        """
        Starting from query-matched entities, traverse the graph up to max_depth hops.
        Returns a list of node dicts with their source chunk IDs.
        """
        if not _graph_cache:
            await self._rebuild_cache(db)

        # Merge all document graphs for cross-doc traversal
        G = nx.DiGraph()
        for doc_graph in _graph_cache.values():
            G = nx.compose(G, doc_graph)

        if G.number_of_nodes() == 0:
            return []

        # Find seed nodes matching query entities
        seed_node_ids = set()
        for node_id, data in G.nodes(data=True):
            node_name = data.get("name", "").lower()
            for qe in query_entities:
                if qe.lower() in node_name or node_name in qe.lower():
                    seed_node_ids.add(node_id)

        if not seed_node_ids:
            return []

        # BFS traversal
        visited = set()
        frontier = list(seed_node_ids)
        result_nodes = []

        for depth in range(max_depth + 1):
            next_frontier = []
            for node_id in frontier:
                if node_id in visited or len(result_nodes) >= max_nodes:
                    break
                visited.add(node_id)
                data = G.nodes[node_id]

                # Find the relation that led here
                relation = None
                for pred in G.predecessors(node_id):
                    if pred in visited:
                        relation = G.edges[pred, node_id].get("relation")
                        break

                result_nodes.append({
                    "entity_id": node_id,
                    "name": data.get("name", ""),
                    "entity_type": data.get("entity_type", ""),
                    "chunk_ids": data.get("chunk_ids", []),
                    "depth": depth,
                    "relation": relation,
                })
                # Queue neighbors
                next_frontier.extend(list(G.successors(node_id)))
                next_frontier.extend(list(G.predecessors(node_id)))

            frontier = [n for n in next_frontier if n not in visited]

        return result_nodes

    async def _rebuild_cache(self, db: AsyncSession) -> None:
        """Reload the graph from the database on startup."""
        entities_result = await db.execute(select(Entity))
        entities = entities_result.scalars().all()

        edges_result = await db.execute(select(GraphEdge))
        edges = edges_result.scalars().all()

        # Group by document
        doc_entities: Dict[str, List[Entity]] = defaultdict(list)
        for entity in entities:
            doc_entities[str(entity.document_id)].append(entity)

        entity_id_map = {str(e.id): e for e in entities}

        for doc_id, ents in doc_entities.items():
            G = nx.DiGraph()
            for e in ents:
                G.add_node(str(e.id), name=e.name, entity_type=e.entity_type, chunk_ids=e.chunk_ids or [])
            _graph_cache[doc_id] = G

        for edge in edges:
            src_id = str(edge.source_entity_id)
            tgt_id = str(edge.target_entity_id)
            src_entity = entity_id_map.get(src_id)
            if src_entity:
                doc_id = str(src_entity.document_id)
                if doc_id in _graph_cache:
                    _graph_cache[doc_id].add_edge(src_id, tgt_id, relation=edge.relation_type)