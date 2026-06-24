import type { Document, QueryResult } from './types'

const BASE = '/api'

export const api = {
    async listDocuments(): Promise<{ documents: Document[]; total: number }> {
        const res = await fetch(`${BASE}/documents/`)
        if (!res.ok) throw new Error('Failed to fetch documents')
        return res.json()
    },

    async deleteDocument(id: string): Promise<void> {
        const res = await fetch(`${BASE}/documents/${id}`, { method: 'DELETE' })
        if (!res.ok) throw new Error('Failed to delete document')
    },

    // Upload returns an EventSource-compatible SSE stream
    uploadDocument(file: File, strategy = 'semantic'): EventSource {
        // We use fetch + ReadableStream for upload since EventSource doesn't support POST
        return null as any // handled separately below
    },

    async query(
        query: string,
        documentIds?: string[],
        topK = 5
    ): Promise<QueryResult> {
        const res = await fetch(`${BASE}/query/`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                query,
                document_ids: documentIds?.length ? documentIds : null,
                top_k: topK,
            }),
        })
        if (!res.ok) {
            const err = await res.json().catch(() => ({}))
            throw new Error(err.detail || 'Query failed')
        }
        return res.json()
    },

    async getHistory(): Promise<any[]> {
        const res = await fetch(`${BASE}/query/history`)
        if (!res.ok) return []
        return res.json()
    },
}

// Upload with SSE progress streaming
export async function uploadWithProgress(
    file: File,
    strategy: string,
    onProgress: (progress: import('./types').IngestionProgress) => void
): Promise<void> {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('strategy', strategy)

    const res = await fetch(`${BASE}/documents/upload`, {
        method: 'POST',
        body: formData,
    })

    if (!res.ok || !res.body) throw new Error('Upload failed')

    const reader = res.body.getReader()
    const decoder = new TextDecoder()
    let buffer = ''

    while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''

        for (const line of lines) {
            if (line.startsWith('data: ')) {
                try {
                    const data = JSON.parse(line.slice(6))
                    onProgress(data)
                } catch { }
            }
        }
    }
}