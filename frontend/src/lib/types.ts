export interface Document {
    id: string
    filename: string
    title?: string
    file_size: number
    page_count: number
    status: 'processing' | 'ready' | 'failed'
    chunk_count: number
    created_at: string
}

export interface IngestionProgress {
    document_id: string
    stage: string
    progress: number
    message: string
    chunk_count?: number
    entity_count?: number
}

export interface RetrievedChunk {
    chunk_id: string
    document_id: string
    filename: string
    content: string
    page_number?: number
    vector_score?: number
    bm25_score?: number
    rrf_score?: number
    rerank_score?: number
    rank_before_rerank?: number
    rank_after_rerank?: number
}

export interface AgentStep {
    step: number
    action: string
    reasoning: string
    result_summary: string
    technique: string
}

export interface GraphNode {
    entity_id: string
    name: string
    entity_type: string
    relation?: string
    depth: number
}

export interface RerankComparison {
    chunk_id: string
    content_preview: string
    rank_before: number
    rank_after: number
    rank_change: number
    rerank_score: number
    vector_score?: number
    bm25_score?: number
}

export interface RerankDetails {
    total_candidates: number
    kept_after_rerank: number
    model: string
    comparisons: RerankComparison[]
    biggest_jumps: RerankComparison[]
}

export interface QueryResult {
    query_id: string
    query: string
    answer: string
    sources: RetrievedChunk[]
    techniques_used: string[]
    agent_trace: AgentStep[]
    graph_trace: GraphNode[]
    rerank_details: RerankDetails
    timings: Record<string, number>
    confidence_score: number
    expanded_queries?: string[]
    hypothetical_answer?: string
}

export type ActiveTab = 'answer' | 'sources' | 'debug' | 'graph'