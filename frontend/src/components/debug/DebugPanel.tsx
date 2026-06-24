import React, { useState } from 'react'
import { ChevronDown, ChevronRight, ArrowUp, ArrowDown, Minus, Brain, Network, Search, Zap } from 'lucide-react'
import type { QueryResult } from '../../lib/types'
import { TechniqueBadge } from '../TechniqueBadge'

interface DebugPanelProps {
    result: QueryResult
}

export function DebugPanel({ result }: DebugPanelProps) {
    const [openSection, setOpenSection] = useState<string | null>('agent')

    const toggle = (s: string) => setOpenSection(prev => prev === s ? null : s)

    return (
        <div className="space-y-2">
            {/* Timing overview */}
            <div className="bg-gray-50 border border-gray-200 rounded-xl p-4">
                <h3 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">Pipeline timings</h3>
                <div className="grid grid-cols-2 gap-x-6 gap-y-1.5">
                    {Object.entries(result.timings).map(([key, ms]) => (
                        <div key={key} className="flex justify-between items-center">
                            <span className="text-xs text-gray-500">{key.replace(/_/g, ' ')}</span>
                            <span className="text-xs font-mono font-medium text-gray-800">{(ms * 1000).toFixed(0)}ms</span>
                        </div>
                    ))}
                    <div className="flex justify-between items-center border-t border-gray-200 pt-1.5 col-span-2 mt-1">
                        <span className="text-xs font-medium text-gray-700">Total</span>
                        <span className="text-xs font-mono font-semibold text-gray-900">
                            {(Object.values(result.timings).reduce((a, b) => a + b, 0) * 1000).toFixed(0)}ms
                        </span>
                    </div>
                </div>
            </div>

            {/* Agent trace */}
            <Section
                id="agent"
                open={openSection === 'agent'}
                onToggle={() => toggle('agent')}
                icon={<Brain size={14} />}
                title="Agent reasoning trace"
                count={result.agent_trace.length}
            >
                <div className="space-y-3">
                    {result.agent_trace.map((step) => (
                        <div key={step.step} className="flex gap-3">
                            <div className="flex-shrink-0 w-5 h-5 rounded-full bg-gray-100 flex items-center justify-center text-xs font-semibold text-gray-600 mt-0.5">
                                {step.step}
                            </div>
                            <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-2 mb-1">
                                    <TechniqueBadge technique={step.technique} />
                                    <span className="text-xs text-gray-500">{step.action.replace(/_/g, ' ')}</span>
                                </div>
                                <p className="text-xs text-gray-600">{step.reasoning}</p>
                                <p className="text-xs text-emerald-700 mt-1 font-medium">→ {step.result_summary}</p>
                            </div>
                        </div>
                    ))}
                </div>
            </Section>

            {/* Query expansion */}
            {result.expanded_queries && result.expanded_queries.length > 0 && (
                <Section
                    id="expansion"
                    open={openSection === 'expansion'}
                    onToggle={() => toggle('expansion')}
                    icon={<Search size={14} />}
                    title="Query expansion"
                    count={result.expanded_queries.length + 1}
                >
                    <div className="space-y-2">
                        <div className="text-xs text-gray-500 font-medium mb-1">Original</div>
                        <div className="bg-white border border-gray-200 rounded-lg p-2.5 text-sm text-gray-700">
                            {result.query}
                        </div>
                        {result.hypothetical_answer && (
                            <>
                                <div className="text-xs text-sky-600 font-medium mt-3">HyDE paragraph (embedded, not shown to user)</div>
                                <div className="bg-sky-50 border border-sky-100 rounded-lg p-2.5 text-xs text-gray-600 italic">
                                    {result.hypothetical_answer}
                                </div>
                            </>
                        )}
                        <div className="text-xs text-amber-600 font-medium mt-3">Multi-query variants</div>
                        {result.expanded_queries.map((q, i) => (
                            <div key={i} className="bg-amber-50 border border-amber-100 rounded-lg p-2.5 text-sm text-gray-700">
                                {q}
                            </div>
                        ))}
                    </div>
                </Section>
            )}

            {/* Re-rank debug */}
            {result.rerank_details?.comparisons?.length > 0 && (
                <Section
                    id="rerank"
                    open={openSection === 'rerank'}
                    onToggle={() => toggle('rerank')}
                    icon={<Zap size={14} />}
                    title="Re-ranking details"
                    count={result.rerank_details.kept_after_rerank}
                >
                    <div className="space-y-1">
                        <p className="text-xs text-gray-500 mb-3">
                            {result.rerank_details.total_candidates} candidates → top {result.rerank_details.kept_after_rerank} kept
                            · model: {result.rerank_details.model}
                        </p>
                        {result.rerank_details.comparisons.map((c) => (
                            <div key={c.chunk_id} className="flex items-start gap-2 py-2 border-b border-gray-100 last:border-0">
                                <RankChange before={c.rank_before} after={c.rank_after} />
                                <div className="flex-1 min-w-0">
                                    <p className="text-xs text-gray-600 truncate">{c.content_preview}</p>
                                    <div className="flex gap-3 mt-1 text-xs text-gray-400">
                                        <span>rerank: <span className="font-medium text-gray-700">{c.rerank_score.toFixed(3)}</span></span>
                                        {c.vector_score && <span>vec: {c.vector_score.toFixed(3)}</span>}
                                        {c.bm25_score && <span>bm25: {c.bm25_score.toFixed(4)}</span>}
                                    </div>
                                </div>
                            </div>
                        ))}
                    </div>
                </Section>
            )}

            {/* Graph trace */}
            {result.graph_trace.length > 0 && (
                <Section
                    id="graph"
                    open={openSection === 'graph'}
                    onToggle={() => toggle('graph')}
                    icon={<Network size={14} />}
                    title="Graph traversal"
                    count={result.graph_trace.length}
                >
                    <div className="space-y-1.5">
                        {result.graph_trace.map((node) => (
                            <div
                                key={node.entity_id}
                                className="flex items-center gap-2"
                                style={{ paddingLeft: `${node.depth * 16}px` }}
                            >
                                {node.depth > 0 && (
                                    <span className="text-xs text-gray-300 font-mono">{node.relation ?? '→'}</span>
                                )}
                                <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-medium ${node.depth === 0 ? 'bg-rose-100 text-rose-700' : 'bg-gray-100 text-gray-600'
                                    }`}>
                                    {node.entity_type}
                                </span>
                                <span className="text-sm text-gray-800">{node.name}</span>
                            </div>
                        ))}
                    </div>
                </Section>
            )}
        </div>
    )
}

function RankChange({ before, after }: { before: number; after: number }) {
    const delta = before - after
    if (delta > 0) return (
        <span className="inline-flex items-center gap-0.5 text-xs font-mono text-emerald-600 min-w-[52px]">
            <ArrowUp size={10} />{before}→{after}
        </span>
    )
    if (delta < 0) return (
        <span className="inline-flex items-center gap-0.5 text-xs font-mono text-red-500 min-w-[52px]">
            <ArrowDown size={10} />{before}→{after}
        </span>
    )
    return (
        <span className="inline-flex items-center gap-0.5 text-xs font-mono text-gray-400 min-w-[52px]">
            <Minus size={10} />{before}→{after}
        </span>
    )
}

function Section({
    id, open, onToggle, icon, title, count, children,
}: {
    id: string
    open: boolean
    onToggle: () => void
    icon: React.ReactNode
    title: string
    count: number
    children: React.ReactNode
}) {
    return (
        <div className="border border-gray-200 rounded-xl overflow-hidden">
            <button
                onClick={onToggle}
                className="w-full flex items-center gap-2 px-4 py-3 bg-white hover:bg-gray-50 transition-colors text-left"
            >
                <span className="text-gray-400">{icon}</span>
                <span className="text-sm font-medium text-gray-700 flex-1">{title}</span>
                <span className="text-xs text-gray-400 font-mono">{count}</span>
                {open ? <ChevronDown size={14} className="text-gray-400" /> : <ChevronRight size={14} className="text-gray-400" />}
            </button>
            {open && (
                <div className="px-4 pb-4 pt-2 bg-white border-t border-gray-100">
                    {children}
                </div>
            )}
        </div>
    )
}