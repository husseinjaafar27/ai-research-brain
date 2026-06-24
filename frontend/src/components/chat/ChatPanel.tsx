import React, { useState, useRef, useEffect } from 'react'
import { Send, Loader2, FileText, ChevronRight, BookOpen, Bug, GitFork, Sparkles } from 'lucide-react'
import { api } from '../../lib/api'
import type { QueryResult, ActiveTab } from '../../lib/types'
import { TechniqueList } from '../TechniqueBadge'
import { DebugPanel } from '../debug/DebugPanel'

interface ChatPanelProps {
    selectedDocIds: string[]
}

interface Message {
    role: 'user' | 'assistant'
    content: string
    result?: QueryResult
}

export function ChatPanel({ selectedDocIds }: ChatPanelProps) {
    const [messages, setMessages] = useState<Message[]>([])
    const [input, setInput] = useState('')
    const [loading, setLoading] = useState(false)
    const [activeTab, setActiveTab] = useState<ActiveTab>('answer')
    const [activeResult, setActiveResult] = useState<QueryResult | null>(null)
    const bottomRef = useRef<HTMLDivElement>(null)
    const textareaRef = useRef<HTMLTextAreaElement>(null)

    useEffect(() => {
        bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
    }, [messages])

    const submit = async () => {
        const q = input.trim()
        if (!q || loading) return

        setInput('')
        setMessages(prev => [...prev, { role: 'user', content: q }])
        setLoading(true)

        try {
            const result = await api.query(
                q,
                selectedDocIds.length ? selectedDocIds : undefined,
                5
            )
            const msg: Message = { role: 'assistant', content: result.answer, result }
            setMessages(prev => [...prev, msg])
            setActiveResult(result)
            setActiveTab('answer')
        } catch (e: any) {
            setMessages(prev => [...prev, {
                role: 'assistant',
                content: `Error: ${e.message}`,
            }])
        } finally {
            setLoading(false)
        }
    }

    const onKeyDown = (e: React.KeyboardEvent) => {
        if (e.key === 'Enter' && !e.shiftKey) {
            e.preventDefault()
            submit()
        }
    }

    return (
        <div className="flex flex-col h-full">
            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 py-4 space-y-6">
                {messages.length === 0 && (
                    <EmptyState />
                )}

                {messages.map((msg, i) => (
                    <div key={i}>
                        {msg.role === 'user' ? (
                            <div className="flex justify-end">
                                <div className="bg-gray-900 text-white rounded-2xl rounded-tr-sm px-4 py-2.5 max-w-lg text-sm">
                                    {msg.content}
                                </div>
                            </div>
                        ) : (
                            <div className="space-y-3">
                                {msg.result && (
                                    <div className="flex items-center gap-2">
                                        <TechniqueList techniques={msg.result.techniques_used} />
                                        <span className="text-xs text-gray-400 ml-auto">
                                            {(msg.result.confidence_score * 100).toFixed(0)}% confidence
                                        </span>
                                    </div>
                                )}

                                {/* Tab bar — only for the active result */}
                                {msg.result && activeResult?.query_id === msg.result.query_id && (
                                    <TabBar
                                        active={activeTab}
                                        onChange={setActiveTab}
                                        result={msg.result}
                                    />
                                )}

                                {/* Content */}
                                <div className="bg-white border border-gray-200 rounded-2xl rounded-tl-sm p-4">
                                    {(!msg.result || activeResult?.query_id !== msg.result.query_id || activeTab === 'answer') && (
                                        <p className="text-sm text-gray-800 leading-relaxed whitespace-pre-wrap">{msg.content}</p>
                                    )}

                                    {msg.result && activeResult?.query_id === msg.result.query_id && (
                                        <>
                                            {activeTab === 'sources' && <SourcesTab result={msg.result} />}
                                            {activeTab === 'debug' && <DebugPanel result={msg.result} />}
                                            {activeTab === 'graph' && <GraphTab result={msg.result} />}
                                        </>
                                    )}
                                </div>

                                {msg.result && activeResult?.query_id !== msg.result.query_id && (
                                    <button
                                        onClick={() => { setActiveResult(msg.result!); setActiveTab('answer') }}
                                        className="text-xs text-brain-600 hover:text-brain-700"
                                    >
                                        Show debug panel →
                                    </button>
                                )}
                            </div>
                        )}
                    </div>
                ))}

                {loading && (
                    <div className="flex items-center gap-2 text-sm text-gray-500">
                        <Loader2 size={14} className="animate-spin" />
                        Running advanced RAG pipeline...
                    </div>
                )}

                <div ref={bottomRef} />
            </div>

            {/* Input */}
            <div className="border-t border-gray-200 bg-white p-4">
                <div className="flex gap-2 items-end max-w-3xl mx-auto">
                    <textarea
                        ref={textareaRef}
                        value={input}
                        onChange={e => setInput(e.target.value)}
                        onKeyDown={onKeyDown}
                        placeholder="Ask anything about your documents..."
                        rows={1}
                        className="flex-1 resize-none rounded-xl border border-gray-200 px-4 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-brain-500 focus:border-transparent"
                        style={{ maxHeight: '120px' }}
                    />
                    <button
                        onClick={submit}
                        disabled={!input.trim() || loading}
                        className="flex-shrink-0 p-2.5 rounded-xl bg-gray-900 text-white hover:bg-gray-800 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                    >
                        <Send size={16} />
                    </button>
                </div>
                {selectedDocIds.length > 0 && (
                    <p className="text-xs text-gray-400 text-center mt-2">
                        Searching {selectedDocIds.length} selected document{selectedDocIds.length > 1 ? 's' : ''}
                    </p>
                )}
            </div>
        </div>
    )
}

function TabBar({ active, onChange, result }: {
    active: ActiveTab
    onChange: (t: ActiveTab) => void
    result: QueryResult
}) {
    const tabs: { id: ActiveTab; label: string; icon: React.ReactNode }[] = [
        { id: 'answer', label: 'Answer', icon: <Sparkles size={12} /> },
        { id: 'sources', label: `Sources (${result.sources.length})`, icon: <BookOpen size={12} /> },
        { id: 'debug', label: 'Debug', icon: <Bug size={12} /> },
        { id: 'graph', label: `Graph (${result.graph_trace.length})`, icon: <GitFork size={12} /> },
    ]

    return (
        <div className="flex gap-1 bg-gray-100 rounded-lg p-1 w-fit">
            {tabs.map(tab => (
                <button
                    key={tab.id}
                    onClick={() => onChange(tab.id)}
                    className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all ${active === tab.id
                            ? 'bg-white text-gray-900 shadow-sm'
                            : 'text-gray-500 hover:text-gray-700'
                        }`}
                >
                    {tab.icon}
                    {tab.label}
                </button>
            ))}
        </div>
    )
}

function SourcesTab({ result }: { result: QueryResult }) {
    return (
        <div className="space-y-3">
            {result.sources.map((source, i) => (
                <div key={source.chunk_id} className="border border-gray-100 rounded-lg p-3">
                    <div className="flex items-center gap-2 mb-2">
                        <span className="w-5 h-5 rounded-full bg-brain-100 text-brain-700 text-xs font-semibold flex items-center justify-center">
                            {i + 1}
                        </span>
                        <span className="text-xs font-medium text-gray-700 truncate flex-1">{source.filename}</span>
                        {source.page_number && (
                            <span className="text-xs text-gray-400">p.{source.page_number}</span>
                        )}
                    </div>
                    <p className="text-xs text-gray-600 leading-relaxed line-clamp-4">{source.content}</p>
                    <div className="flex gap-3 mt-2 text-xs text-gray-400">
                        {source.rerank_score != null && (
                            <span>rerank: <span className="text-gray-700 font-medium">{source.rerank_score.toFixed(3)}</span></span>
                        )}
                        {source.vector_score != null && (
                            <span>vec: {source.vector_score.toFixed(3)}</span>
                        )}
                        {source.rank_before_rerank != null && source.rank_after_rerank != null && (
                            <span className="ml-auto">rank {source.rank_before_rerank} → {source.rank_after_rerank}</span>
                        )}
                    </div>
                </div>
            ))}
        </div>
    )
}

function GraphTab({ result }: { result: QueryResult }) {
    if (result.graph_trace.length === 0) {
        return (
            <p className="text-sm text-gray-500 text-center py-4">
                No entities found in query — Graph RAG was skipped for this question.
            </p>
        )
    }

    return (
        <div className="space-y-2">
            <p className="text-xs text-gray-500 mb-3">
                Entities traversed in the knowledge graph, starting from seed entities in your query.
            </p>
            {result.graph_trace.map((node) => (
                <div
                    key={node.entity_id}
                    className="flex items-center gap-2"
                    style={{ paddingLeft: `${node.depth * 20}px` }}
                >
                    {node.depth > 0 && (
                        <>
                            <ChevronRight size={12} className="text-gray-300" />
                            {node.relation && (
                                <span className="text-xs text-gray-400 italic">{node.relation}</span>
                            )}
                        </>
                    )}
                    <span className={`px-2 py-0.5 rounded text-xs font-medium ${node.depth === 0 ? 'bg-rose-100 text-rose-700' : 'bg-gray-100 text-gray-600'
                        }`}>
                        {node.entity_type}
                    </span>
                    <span className="text-sm text-gray-800">{node.name}</span>
                    {node.depth === 0 && (
                        <span className="text-xs text-gray-400 ml-auto">seed</span>
                    )}
                </div>
            ))}
        </div>
    )
}

function EmptyState() {
    const examples = [
        "What methodology did the authors use?",
        "Summarize the key findings",
        "What are the limitations of this approach?",
        "How does this compare to prior work?",
    ]

    return (
        <div className="flex flex-col items-center justify-center h-full py-16 space-y-6">
            <div className="p-4 rounded-2xl bg-gradient-to-br from-brain-50 to-violet-50 border border-brain-100">
                <Sparkles size={28} className="text-brain-500" />
            </div>
            <div className="text-center">
                <h2 className="text-lg font-semibold text-gray-800 mb-1">Ask your documents anything</h2>
                <p className="text-sm text-gray-500 max-w-sm">
                    5 advanced RAG techniques work together to find the best answer.
                </p>
            </div>
            <div className="grid grid-cols-2 gap-2 max-w-sm w-full">
                {examples.map(ex => (
                    <button
                        key={ex}
                        className="text-left text-xs text-gray-600 bg-white border border-gray-200 rounded-lg px-3 py-2 hover:border-brain-300 hover:text-brain-700 transition-colors"
                    >
                        {ex}
                    </button>
                ))}
            </div>
        </div>
    )
}