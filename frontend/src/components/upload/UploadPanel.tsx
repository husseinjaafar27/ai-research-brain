import React, { useCallback, useState } from 'react'
import { Upload, FileText, CheckCircle, AlertCircle, Loader2, X } from 'lucide-react'
import { uploadWithProgress } from '../../lib/api'
import type { IngestionProgress } from '../../lib/types'

interface UploadPanelProps {
    onComplete: () => void
}

interface UploadItem {
    file: File
    status: 'uploading' | 'complete' | 'error'
    progress: IngestionProgress | null
    error?: string
}

export function UploadPanel({ onComplete }: UploadPanelProps) {
    const [dragging, setDragging] = useState(false)
    const [uploads, setUploads] = useState<UploadItem[]>([])
    const [strategy, setStrategy] = useState('semantic')

    const processFile = useCallback(async (file: File) => {
        if (!file.name.toLowerCase().endsWith('.pdf')) return

        const item: UploadItem = { file, status: 'uploading', progress: null }
        setUploads(prev => [item, ...prev])

        try {
            await uploadWithProgress(file, strategy, (progress) => {
                setUploads(prev =>
                    prev.map(u =>
                        u.file === file ? { ...u, progress } : u
                    )
                )
            })
            setUploads(prev =>
                prev.map(u => u.file === file ? { ...u, status: 'complete' } : u)
            )
            onComplete()
        } catch (e: any) {
            setUploads(prev =>
                prev.map(u =>
                    u.file === file ? { ...u, status: 'error', error: e.message } : u
                )
            )
        }
    }, [strategy, onComplete])

    const onDrop = useCallback((e: React.DragEvent) => {
        e.preventDefault()
        setDragging(false)
        Array.from(e.dataTransfer.files).forEach(processFile)
    }, [processFile])

    const onFileInput = (e: React.ChangeEvent<HTMLInputElement>) => {
        Array.from(e.target.files ?? []).forEach(processFile)
        e.target.value = ''
    }

    return (
        <div className="space-y-4">
            {/* Strategy selector */}
            <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-gray-500 uppercase tracking-wide whitespace-nowrap">Chunk strategy</span>
                <div className="flex rounded-lg border border-gray-200 overflow-hidden text-xs min-w-0">
                    {(['semantic', 'fixed', 'sentence_window'] as const).map(s => (
                        <button
                            key={s}
                            onClick={() => setStrategy(s)}
                            className={`px-3 py-1.5 font-medium transition-colors whitespace-nowrap ${strategy === s
                                    ? 'bg-gray-900 text-white'
                                    : 'bg-white text-gray-600 hover:bg-gray-50'
                                }`}
                        >
                            {s === 'sentence_window' ? 'sent. window' : s}
                        </button>
                    ))}
                </div>
            </div>

            {/* Drop zone */}
            <label
                onDrop={onDrop}
                onDragOver={e => { e.preventDefault(); setDragging(true) }}
                onDragLeave={() => setDragging(false)}
                className={`flex flex-col items-center justify-center gap-3 p-8 border-2 border-dashed rounded-xl cursor-pointer transition-all ${dragging
                        ? 'border-brain-500 bg-brain-50'
                        : 'border-gray-200 bg-white hover:border-gray-300 hover:bg-gray-50'
                    }`}
            >
                <div className={`p-3 rounded-full ${dragging ? 'bg-brain-100' : 'bg-gray-100'}`}>
                    <Upload size={20} className={dragging ? 'text-brain-600' : 'text-gray-500'} />
                </div>
                <div className="text-center">
                    <p className="text-sm font-medium text-gray-700">Drop PDFs here or click to browse</p>
                    <p className="text-xs text-gray-400 mt-1">Research papers, reports, books — any PDF</p>
                </div>
                <input type="file" accept=".pdf" multiple className="hidden" onChange={onFileInput} />
            </label>

            {/* Upload items */}
            {uploads.length > 0 && (
                <div className="space-y-2">
                    {uploads.map((item, i) => (
                        <UploadItemRow key={i} item={item} />
                    ))}
                </div>
            )}
        </div>
    )
}

function UploadItemRow({ item }: { item: UploadItem }) {
    const p = item.progress
    const pct = p?.progress ?? 0
    const stageLabels: Record<string, string> = {
        parsing: 'Parsing PDF...',
        chunking: 'Chunking text...',
        embedding: 'Generating embeddings...',
        graph_extraction: 'Extracting entities...',
        ready: 'Indexed',
        complete: 'Ready',
        error: 'Failed',
    }

    return (
        <div className="bg-white border border-gray-200 rounded-lg p-3 space-y-2">
            <div className="flex items-center gap-2">
                <FileText size={14} className="text-gray-400 flex-shrink-0" />
                <span className="text-sm font-medium text-gray-700 truncate flex-1">{item.file.name}</span>
                {item.status === 'uploading' && <Loader2 size={14} className="animate-spin text-brain-500" />}
                {item.status === 'complete' && <CheckCircle size={14} className="text-emerald-500" />}
                {item.status === 'error' && <AlertCircle size={14} className="text-red-500" />}
            </div>

            {item.status === 'uploading' && (
                <>
                    <div className="w-full bg-gray-100 rounded-full h-1.5">
                        <div
                            className="bg-brain-500 h-1.5 rounded-full transition-all duration-300"
                            style={{ width: `${pct}%` }}
                        />
                    </div>
                    <p className="text-xs text-gray-500">
                        {p ? (stageLabels[p.stage] ?? p.message) : 'Uploading...'}
                        {p?.chunk_count ? ` · ${p.chunk_count} chunks` : ''}
                    </p>
                </>
            )}

            {item.status === 'complete' && p && (
                <p className="text-xs text-emerald-600">{p.message}</p>
            )}

            {item.status === 'error' && (
                <p className="text-xs text-red-500">{item.error}</p>
            )}
        </div>
    )
}