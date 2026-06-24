#!/bin/bash
set -e

echo "🧠 AI Research Brain — Setup"
echo "================================"

# ── PostgreSQL ──────────────────────────────────────────────────────────────
echo ""
echo "1. Setting up PostgreSQL..."
createdb ai_research_brain 2>/dev/null || echo "   Database already exists"
psql ai_research_brain -c "CREATE EXTENSION IF NOT EXISTS vector;" 2>/dev/null || true
psql ai_research_brain -c "CREATE EXTENSION IF NOT EXISTS pg_trgm;" 2>/dev/null || true
echo "   ✓ PostgreSQL ready"

# ── Backend ──────────────────────────────────────────────────────────────────
echo ""
echo "2. Installing backend dependencies..."
cd backend
pip3 install -r requirements.txt --break-system-packages -q

# Download spaCy model for Graph RAG
python3 -m spacy download en_core_web_sm 2>/dev/null || echo "   (spaCy model download — may need manual run)"

# Create .env from example if not exists
if [ ! -f .env ]; then
  cp .env.example .env
  echo "   ⚠️  Created backend/.env — fill in your API keys!"
fi
echo "   ✓ Backend ready"

# ── Frontend ─────────────────────────────────────────────────────────────────
echo ""
echo "3. Installing frontend dependencies..."
cd ../frontend
npm install -q
echo "   ✓ Frontend ready"

# ── MCP Server ────────────────────────────────────────────────────────────────
echo ""
echo "4. Installing MCP server dependencies..."
cd ../mcp-server
npm install -q
echo "   ✓ MCP server ready"

cd ..
echo ""
echo "================================"
echo "✓ Setup complete!"
echo ""
echo "NEXT STEPS:"
echo "  1. Edit backend/.env and add your API keys:"
echo "     - ANTHROPIC_API_KEY"
echo "     - OPENAI_API_KEY  (for embeddings)"
echo "     - COHERE_API_KEY  (for re-ranking — free tier works)"
echo ""
echo "  2. Start the backend:"
echo "     cd backend && uvicorn app.main:app --reload"
echo ""
echo "  3. Start the frontend (new terminal):"
echo "     cd frontend && npm run dev"
echo ""
echo "  4. Open http://localhost:5173"
echo ""
echo "  5. Optional — add MCP to Claude Code:"
echo '     claude mcp add research-brain -- node mcp-server/dist/index.js'
echo "     (run: cd mcp-server && npm run build  first)"