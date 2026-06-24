import React, { useState, useEffect, useCallback } from 'react'
import { FileText, Trash2, CheckSquare, Square, RefreshCw, Plus, Brain } from 'lucide-react'
import { api } from '../lib/api'
import type { Document } from '../lib/types'
import { UploadPanel } from '../components/upload/UploadPanel'
import { ChatPanel } from '../components/chat/ChatPanel'

export function App() {
    const [documents, setDocuments] = useState<Document[]>([])
    const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set())
    const [showUpload, setShowUpload] = useState(false)
    const [loading, setLoading] = useState(true)

    const loadDocs = useCallback(async () => {
        try {
            const { documents } = await api.listDocuments()
            setDocuments(documents)
        } finally {
            setLoading(false)
        }
    }, [])

    useEffect(() => { loadDocs() }, [loadDocs])

    const toggleSelect = (id: string) => {
        setSelectedIds(prev => {
            const next = new Set(prev)
            next.has(id) ? next.delete(id) : next.add(id)
            return next
        })
    }

    const deleteDoc = async (id: string, e: React.MouseEvent) => {
        e.stopPropagation()
        if (!confirm('Delete this document?')) return
        await api.deleteDocument(id)
        setSelectedIds(prev => { const n = new Set(prev); n.delete(id); return n })
        loadDocs()
    }

    const formatSize = (bytes: number) => {
        if (bytes < 1024) return `${bytes}B`
        if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)}KB`
        return `${(bytes / 1024 / 1024).toFixed(1)}MB`
    }

    return (
        <div className="flex h-screen bg-gray-50 overflow-hidden">
            {/* Sidebar */}
            <aside className="w-72 flex-shrink-0 bg-white border-r border-gray-200 flex flex-col">
                {/* Header */}
                <div className="p-4 border-b border-gray-200">
                    <div className="flex items-center gap-2 mb-4">
                        <div className="p-1.5 rounded-lg bg-brain-600">
                            <Brain size={16} className="text-white" />
                        </div>
                        <div>
                            <h1 className="text-sm font-semibold text-gray-900">Research Brain</h1>
                            <p className="text-xs text-gray-400">Advanced RAG</p>
                        </div>
                    </div>

                    <button
                        onClick={() => setShowUpload(!showUpload)}
                        className="w-full flex items-center justify-center gap-1.5 px-3 py-2 bg-gray-900 text-white text-xs font-medium rounded-lg hover:bg-gray-800 transition-colors"
                    >
                        <Plus size={13} />
                        Add documents
                    </button>
                </div>

                {/* Upload panel */}
                {showUpload && (
                    <div className="p-3 border-b border-gray-200 bg-gray-50">
                        <UploadPanel onComplete={() => { loadDocs(); }} />
                    </div>
                )}

                {/* Document list */}
                <div className="flex-1 overflow-y-auto p-3">
                    <div className="flex items-center justify-between mb-2">
                        <span className="text-xs font-medium text-gray-500 uppercase tracking-wide">
                            Documents ({documents.length})
                        </span>
                        <button onClick={loadDocs} className="p-1 hover:bg-gray-100 rounded">
                            <RefreshCw size={11} className="text-gray-400" />
                        </button>
                    </div>

                    {loading ? (
                        <div className="space-y-2">
                            {[...Array(3)].map((_, i) => (
                                <div key={i} className="h-14 bg-gray-100 rounded-lg animate-pulse" />
                            ))}
                        </div>
                    ) : documents.length === 0 ? (
                        <div className="text-center py-8">
                            <FileText size={24} className="text-gray-300 mx-auto mb-2" />
                            <p className="text-xs text-gray-400">Upload PDFs to get started</p>
                        </div>
                    ) : (
                        <div className="space-y-1">
                            {documents.map(doc => (
                                <DocRow
                                    key={doc.id}
                                    doc={doc}
                                    selected={selectedIds.has(doc.id)}
                                    onToggle={() => toggleSelect(doc.id)}
                                    onDelete={(e) => deleteDoc(doc.id, e)}
                                    formatSize={formatSize}
                                />
                            ))}
                        </div>
                    )}
                </div>

                {/* Technique legend */}
                <div className="p-3 border-t border-gray-100">
                    <p className="text-xs font-medium text-gray-400 mb-2 uppercase tracking-wide">Active techniques</p>
                    <div className="flex flex-wrap gap-1">
                        {['Hybrid', 'HyDE', 'Multi-Q', 'Rerank', 'Graph'].map(t => (
                            <span key={t} className="text-xs px-1.5 py-0.5 bg-gray-100 text-gray-500 rounded">
                                {t}
                            </span>
                        ))}
                    </div>
                </div>
            </aside>

            {/* Main area */}
            <main className="flex-1 flex flex-col min-w-0">
                {selectedIds.size > 0 && (
                    <div className="px-4 py-2 bg-brain-50 border-b border-brain-100 text-xs text-brain-700">
                        Searching {selectedIds.size} document{selectedIds.size > 1 ? 's' : ''} ·{' '}
                        <button onClick={() => setSelectedIds(new Set())} className="underline">
                            clear selection
                        </button>
                    </div>
                )}
                <div className="flex-1 min-h-0">
                    <ChatPanel selectedDocIds={Array.from(selectedIds)} />
                </div>
            </main>
        </div>
    )
}

function DocRow({
    doc, selected, onToggle, onDelete, formatSize,
}: {
    doc: Document
    selected: boolean
    onToggle: () => void
    onDelete: (e: React.MouseEvent) => void
    formatSize: (b: number) => string
}) {
    const statusColor = {
        ready: 'bg-emerald-400',
        processing: 'bg-amber-400 animate-pulse-slow',
        failed: 'bg-red-400',
    }[doc.status]

    return (
        <button
            onClick={onToggle}
            className={`w-full text-left flex items-start gap-2 p-2.5 rounded-lg transition-colors group ${selected ? 'bg-brain-50 border border-brain-200' : 'hover:bg-gray-50 border border-transparent'
                }`}
        >
            <div className="flex-shrink-0 mt-0.5">
                {selected ? (
                    <CheckSquare size={14} className="text-brain-600" />
                ) : (
                    <Square size={14} className="text-gray-300" />
                )}
            </div>
            <div className="flex-1 min-w-0">
                <p className="text-xs font-medium text-gray-800 truncate">{doc.filename}</p>
                <div className="flex items-center gap-2 mt-0.5">
                    <div className={`w-1.5 h-1.5 rounded-full ${statusColor}`} />
                    <span className="text-xs text-gray-400">
                        {doc.chunk_count} chunks · {formatSize(doc.file_size)}
                    </span>
                </div>
            </div>
            <button
                onClick={onDelete}
                className="opacity-0 group-hover:opacity-100 p-1 hover:bg-gray-100 rounded transition-opacity"
            >
                <Trash2 size={11} className="text-gray-400" />
            </button>
        </button>
    )
}