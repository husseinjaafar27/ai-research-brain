#!/usr/bin/env node
/**
 * MCP Server for AI Research Brain
 * Lets Claude Code trigger RAG queries directly from the terminal.
 *
 * Tools:
 *   search_brain    — query all documents with full advanced RAG
 *   ingest_pdf      — upload and index a local PDF file
 *   list_documents  — list indexed documents
 *   explain_retrieval — show debug trace for a query
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
    CallToolRequestSchema,
    ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { readFileSync } from "fs";
import { basename } from "path";

const API_BASE = process.env.BRAIN_API_URL ?? "http://localhost:8000/api";

const server = new Server(
    { name: "ai-research-brain", version: "1.0.0" },
    { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
    tools: [
        {
            name: "search_brain",
            description:
                "Query the AI Research Brain using all 5 advanced RAG techniques: hybrid search, HyDE, multi-query, re-ranking, and Graph RAG. Returns a cited answer.",
            inputSchema: {
                type: "object",
                properties: {
                    query: {
                        type: "string",
                        description: "The question to answer from indexed documents",
                    },
                    top_k: {
                        type: "number",
                        description: "Number of sources to use (default: 5)",
                    },
                },
                required: ["query"],
            },
        },
        {
            name: "ingest_pdf",
            description: "Index a local PDF file into the Research Brain",
            inputSchema: {
                type: "object",
                properties: {
                    file_path: {
                        type: "string",
                        description: "Absolute path to the PDF file",
                    },
                    strategy: {
                        type: "string",
                        enum: ["semantic", "fixed", "sentence_window"],
                        description: "Chunking strategy (default: semantic)",
                    },
                },
                required: ["file_path"],
            },
        },
        {
            name: "list_documents",
            description: "List all indexed documents in the Research Brain",
            inputSchema: {
                type: "object",
                properties: {},
            },
        },
        {
            name: "explain_retrieval",
            description:
                "Run a query and return the full debug trace: which techniques fired, re-rank scores, graph nodes traversed",
            inputSchema: {
                type: "object",
                properties: {
                    query: {
                        type: "string",
                        description: "The question to analyze",
                    },
                },
                required: ["query"],
            },
        },
    ],
}));

server.setRequestHandler(CallToolRequestSchema, async (req) => {
    const { name, arguments: args } = req.params;

    try {
        if (name === "search_brain") {
            const res = await fetch(`${API_BASE}/query/`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    query: args.query,
                    top_k: args.top_k ?? 5,
                }),
            });
            if (!res.ok) throw new Error(`Query failed: ${res.statusText}`);
            const data = await res.json();

            const sources = data.sources
                .map(
                    (s: any, i: number) =>
                        `[${i + 1}] ${s.filename}${s.page_number ? ` p.${s.page_number}` : ""} (rerank: ${s.rerank_score?.toFixed(3) ?? "n/a"})`
                )
                .join("\n");

            return {
                content: [
                    {
                        type: "text",
                        text: `**Answer** (confidence: ${(data.confidence_score * 100).toFixed(0)}%)\n\n${data.answer}\n\n**Sources**\n${sources}\n\n**Techniques used**: ${data.techniques_used.join(", ")}`,
                    },
                ],
            };
        }

        if (name === "ingest_pdf") {
            const fileBuffer = readFileSync(args.file_path as string);
            const filename = basename(args.file_path as string);
            const blob = new Blob([fileBuffer], { type: "application/pdf" });

            const formData = new FormData();
            formData.append("file", blob, filename);
            formData.append("strategy", (args.strategy as string) ?? "semantic");

            const res = await fetch(`${API_BASE}/documents/upload`, {
                method: "POST",
                body: formData,
            });

            if (!res.ok) throw new Error(`Upload failed: ${res.statusText}`);

            // Read SSE stream
            const reader = res.body!.getReader();
            const decoder = new TextDecoder();
            let lastMessage = "";
            let buffer = "";

            while (true) {
                const { done, value } = await reader.read();
                if (done) break;
                buffer += decoder.decode(value, { stream: true });
                const lines = buffer.split("\n");
                buffer = lines.pop() ?? "";
                for (const line of lines) {
                    if (line.startsWith("data: ")) {
                        try {
                            const data = JSON.parse(line.slice(6));
                            lastMessage = data.message;
                        } catch { }
                    }
                }
            }

            return {
                content: [
                    { type: "text", text: `✓ Ingested: ${filename}\n${lastMessage}` },
                ],
            };
        }

        if (name === "list_documents") {
            const res = await fetch(`${API_BASE}/documents/`);
            if (!res.ok) throw new Error("Failed to list documents");
            const data = await res.json();

            const list = data.documents
                .map(
                    (d: any) =>
                        `• ${d.filename} — ${d.chunk_count} chunks, status: ${d.status}`
                )
                .join("\n");

            return {
                content: [
                    {
                        type: "text",
                        text: `${data.total} document(s) indexed:\n\n${list || "None yet."}`,
                    },
                ],
            };
        }

        if (name === "explain_retrieval") {
            const res = await fetch(`${API_BASE}/query/`, {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ query: args.query, top_k: 5 }),
            });
            if (!res.ok) throw new Error("Query failed");
            const data = await res.json();

            const steps = data.agent_trace
                .map(
                    (s: any) =>
                        `Step ${s.step} [${s.technique}]\n  → ${s.result_summary}`
                )
                .join("\n");

            const timings = Object.entries(data.timings)
                .map(([k, v]) => `  ${k}: ${((v as number) * 1000).toFixed(0)}ms`)
                .join("\n");

            const rerank = data.rerank_details?.biggest_jumps
                ?.map(
                    (j: any) =>
                        `  rank ${j.rank_before} → ${j.rank_after} (score: ${j.rerank_score})`
                )
                .join("\n");

            return {
                content: [
                    {
                        type: "text",
                        text: [
                            `**Query**: ${data.query}`,
                            `**Techniques**: ${data.techniques_used.join(", ")}`,
                            `**Confidence**: ${(data.confidence_score * 100).toFixed(0)}%`,
                            "",
                            "**Agent trace**:",
                            steps,
                            "",
                            "**Timings**:",
                            timings,
                            "",
                            "**Biggest re-rank jumps**:",
                            rerank || "  (none)",
                        ].join("\n"),
                    },
                ],
            };
        }

        throw new Error(`Unknown tool: ${name}`);
    } catch (e: any) {
        return {
            content: [{ type: "text", text: `Error: ${e.message}` }],
            isError: true,
        };
    }
});

async function main() {
    const transport = new StdioServerTransport();
    await server.connect(transport);
    console.error("AI Research Brain MCP server running");
}

main().catch(console.error);