import React from 'react'

const TECHNIQUE_META: Record<string, { label: string; cls: string }> = {
    'hybrid-search': { label: 'Hybrid search', cls: 'badge-hybrid' },
    'HyDE': { label: 'HyDE', cls: 'badge-hyde' },
    'multi-query': { label: 'Multi-query', cls: 'badge-multiquery' },
    're-ranking': { label: 'Re-ranking', cls: 'badge-rerank' },
    'graph-RAG': { label: 'Graph RAG', cls: 'badge-graph' },
    'agentic': { label: 'Agentic', cls: 'badge-agentic' },
}

export function TechniqueBadge({ technique }: { technique: string }) {
    const meta = TECHNIQUE_META[technique] ?? { label: technique, cls: 'bg-gray-100 text-gray-600' }
    return (
        <span className={`technique-badge ${meta.cls}`}>
            {meta.label}
        </span>
    )
}

export function TechniqueList({ techniques }: { techniques: string[] }) {
    return (
        <div className="flex flex-wrap gap-1.5">
            {techniques.map(t => <TechniqueBadge key={t} technique={t} />)}
        </div>
    )
}