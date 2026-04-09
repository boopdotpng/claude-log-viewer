import FlexSearch from "flexsearch";
import type { SearchChunk } from "./types";

// --- State ---

let indexBuilt = false;
const flexIndex = new (FlexSearch as any).Index({ tokenize: "forward" });
const chunkMap = new Map<number, SearchChunk>();

let embeddingsMatrix: Float32Array | null = null;
let embeddingChunkIds: string[] = [];
let dims = 0;

let embedder: ((text: string, opts: object) => Promise<any>) | null = null;
let embedderLoading = false;
let semanticReady = false;
let embedderLoadError: string | null = null;

// --- Public API ---

export async function initSearch(): Promise<void> {
  if (indexBuilt) return;

  let chunks: SearchChunk[];
  try {
    const res = await fetch("./data/search/chunks.json");
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    chunks = await res.json();
  } catch (e) {
    console.warn("[search] Could not load chunks.json:", e);
    chunks = [];
  }

  chunks.forEach((chunk, i) => {
    flexIndex.add(i, chunk.preview);
    chunkMap.set(i, chunk);
  });

  indexBuilt = true;

  // Load embeddings opportunistically (non-blocking)
  loadEmbeddings().catch((e) =>
    console.warn("[search] Could not load embeddings.bin:", e)
  );
}

export async function fullTextSearch(query: string): Promise<SearchChunk[]> {
  if (!query.trim()) return [];
  if (!indexBuilt) await initSearch();

  const ids: number[] = flexIndex.search(query, { limit: 20 });
  return ids.map((id) => chunkMap.get(id)!).filter(Boolean);
}

export async function semanticSearch(query: string): Promise<SearchChunk[]> {
  if (!query.trim()) return [];
  if (!indexBuilt) await initSearch();

  // Ensure embedder is loaded
  if (!embedder) {
    await loadEmbedder();
  }
  if (!embedder) return [];

  // Wait for embeddings matrix if it hasn't loaded yet
  if (!embeddingsMatrix) {
    try {
      await loadEmbeddings();
    } catch {
      return [];
    }
  }
  if (!embeddingsMatrix || embeddingChunkIds.length === 0) return [];

  // Embed the query
  const output = await embedder(query, { pooling: "mean", normalize: true });
  const queryVec: Float32Array =
    output.data instanceof Float32Array ? output.data : new Float32Array(output.data);

  // Cosine similarity (embeddings are already normalized, so dot product == cosine sim)
  const k = 20;
  const scores: { idx: number; score: number }[] = [];
  const n = embeddingChunkIds.length;

  for (let i = 0; i < n; i++) {
    let dot = 0;
    const offset = i * dims;
    for (let d = 0; d < dims; d++) {
      dot += queryVec[d] * embeddingsMatrix[offset + d];
    }
    scores.push({ idx: i, score: dot });
  }

  scores.sort((a, b) => b.score - a.score);
  const topK = scores.slice(0, k);

  // Map back to SearchChunk via chunkMap (keyed by numeric index matching embeddingChunkIds order)
  const results: SearchChunk[] = [];
  for (const { idx } of topK) {
    const chunkId = embeddingChunkIds[idx];
    // Find in chunkMap by id field
    for (const chunk of chunkMap.values()) {
      if (chunk.id === chunkId) {
        results.push(chunk);
        break;
      }
    }
  }
  return results;
}

export function isSemanticReady(): boolean {
  return semanticReady;
}

export function isEmbedderLoading(): boolean {
  return embedderLoading;
}

export function getEmbedderError(): string | null {
  return embedderLoadError;
}

export function resetSearch(): void {
  indexBuilt = false;
  flexIndex.clear();
  chunkMap.clear();
  embeddingsMatrix = null;
  embeddingChunkIds = [];
  dims = 0;
}

// --- Internal helpers ---

async function loadEmbeddings(): Promise<void> {
  if (embeddingsMatrix) return;

  const res = await fetch("./data/search/embeddings.bin");
  if (!res.ok) throw new Error(`HTTP ${res.status}`);

  const buf = await res.arrayBuffer();
  const view = new DataView(buf);
  const nChunks = view.getUint32(0, true);
  dims = view.getUint32(4, true);

  const floatData = new Float32Array(buf, 8, nChunks * dims);
  embeddingsMatrix = floatData;

  // Chunk IDs are stored in order matching the rows; map by position to chunkMap
  // We use the insertion order of chunkMap (which mirrors chunks.json order)
  embeddingChunkIds = Array.from(chunkMap.values()).map((c) => c.id);
}

async function loadEmbedder(): Promise<void> {
  if (embedder || embedderLoading) return;
  embedderLoading = true;
  try {
    const { pipeline, env } = await import("@xenova/transformers");
    // Force fetching from HF CDN, not local server
    env.allowLocalModels = false;
    env.allowRemoteModels = true;
    // Use single-threaded WASM to avoid SharedArrayBuffer/COOP/COEP issues
    env.backends.onnx.wasm.numThreads = 1;
    const pipe = await pipeline(
      "feature-extraction",
      "Xenova/all-MiniLM-L6-v2"
    );
    embedder = pipe as any;
    semanticReady = true;
  } catch (e) {
    console.error("[search] Could not load embedding model:", e);
    embedderLoadError = String(e instanceof Error ? e.message : e);
  } finally {
    embedderLoading = false;
  }
}
