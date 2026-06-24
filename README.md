# 🧠 AI Research Brain — Week 7

> Upload PDFs → ask questions → a 5-technique advanced RAG pipeline answers with citations and a live debug panel showing every step.

## What's inside

| Technique | What it solves |
|---|---|
| **Hybrid search** (pgvector + BM25 RRF) | Finds both semantic matches AND exact keyword matches |
| **HyDE** (Hypothetical Document Embeddings) | Embeds a generated answer instead of the query — closer to real answer chunks |
| **Multi-query expansion** | Rewrites your question 3 ways — catches what the original phrasing misses |
| **Cross-encoder re-ranking** (Cohere) | Re-scores top-50 candidates together with the query — much better than bi-encoder ranking |
| **Graph RAG** (spaCy + NetworkX) | Extracts entities and relationships — enables multi-hop answers |

## Tech stack

```
backend/   FastAPI + SQLAlchemy (async) + PostgreSQL + pgvector
           LangGraph orchestrator (agentic loop)
           Anthropic Claude API (generation + HyDE + query expansion)
           OpenAI API (text-embedding-3-small)
           Cohere API (rerank-english-v3.0)
           spaCy (entity extraction for Graph RAG)
           NetworkX (in-memory graph traversal)

frontend/  React + TypeScript + Tailwind
           SSE for upload progress
           WebSocket for live query trace
           4-tab result view: Answer / Sources / Debug / Graph

mcp-server/ Claude Code integration
            search_brain | ingest_pdf | list_documents | explain_retrieval
```

## Quick start

```bash
# 1. Run setup
chmod +x setup.sh && ./setup.sh

# 2. Add API keys to backend/.env
ANTHROPIC_API_KEY=...
OPENAI_API_KEY=...
COHERE_API_KEY=...   # free tier: https://cohere.com

# 3. Start backend (from inside backend/)
cd backend && uvicorn app.main:app --reload

# 4. Start frontend (new terminal)
cd frontend && npm run dev

# 5. Open http://localhost:5173
```

## How the pipeline works

```
User query
    │
    ▼
┌─────────────────────────────────────┐
│  Agentic Orchestrator (LangGraph)   │
│                                     │
│  1. HyDE: generate hypothetical     │
│     answer → embed it               │
│  2. Multi-query: 3 phrasings        │
│  3. Hybrid search (vector + BM25)   │
│     fused with RRF                  │
│  4. Graph RAG: traverse entity      │
│     graph for multi-hop answers     │
│  5. Cohere re-rank top-50 → top-5   │
│  6. Evaluate confidence             │
│     → loop if too low (max 2x)      │
│  7. Generate answer with citations  │
└─────────────────────────────────────┘
    │
    ▼
Answer + debug panel in UI
```

## Project structure

```
ai-research-brain/
├── backend/
│   └── app/
│       ├── agents/
│       │   └── rag_orchestrator.py   ← LangGraph agent
│       ├── services/
│       │   ├── ingestion/
│       │   │   ├── pdf_ingestor.py   ← 3 chunking strategies
│       │   │   └── embedder.py       ← OpenAI embeddings
│       │   ├── retrieval/
│       │   │   ├── hybrid_search.py  ← vector + BM25 + RRF
│       │   │   ├── query_expansion.py← HyDE + multi-query
│       │   │   └── reranker.py       ← Cohere re-ranking
│       │   └── graph/
│       │       └── graph_rag.py      ← spaCy + NetworkX
│       ├── api/
│       │   ├── documents.py          ← upload + list + delete
│       │   └── query.py              ← RAG endpoint + WebSocket
│       └── models/models.py          ← DB schema
├── frontend/
│   └── src/
│       ├── components/
│       │   ├── chat/ChatPanel.tsx    ← main Q&A UI
│       │   ├── upload/UploadPanel.tsx← drag-drop + progress
│       │   └── debug/DebugPanel.tsx  ← the killer feature
│       └── pages/App.tsx             ← sidebar + layout
└── mcp-server/
    └── index.ts                      ← Claude Code integration
```

## MCP server (Claude Code)

```bash
# Build
cd mcp-server && npm run build

# Register with Claude Code
claude mcp add research-brain -- node /path/to/mcp-server/dist/index.js

# Use from terminal
> search_brain "What are the key findings of the paper?"
> ingest_pdf "/Users/me/papers/attention.pdf"
> explain_retrieval "How does multi-head attention work?"
```

## Chunking strategies explained

| Strategy | Best for | How it works |
|---|---|---|
| `semantic` | Papers, reports with structure | Splits on paragraph breaks, merges short paragraphs |
| `fixed` | Long documents, books | Fixed character size with overlap |
| `sentence_window` | Factoid QA | Each sentence gets N surrounding sentences for context |

## Costs

- OpenAI embeddings: ~$0.001 per 100 pages (very cheap)
- Cohere re-ranking: free tier = 1000 calls/month
- Claude API: ~$0.003 per query (claude-sonnet-4-6)