import type { SearchChunk } from "./types";

// Placeholder — will be implemented in feat/search branch
export async function initSearch(_chunks: SearchChunk[]): Promise<void> {}
export async function fullTextSearch(_query: string): Promise<SearchChunk[]> { return []; }
export async function semanticSearch(_query: string): Promise<SearchChunk[]> { return []; }
