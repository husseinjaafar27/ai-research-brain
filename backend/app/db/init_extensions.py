from sqlalchemy.ext.asyncio import AsyncConnection
from sqlalchemy import text


async def initialize_extensions(conn: AsyncConnection) -> None:
    """Enable pgvector and set up full-text search."""
    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    print("✓ pgvector and pg_trgm extensions ready")