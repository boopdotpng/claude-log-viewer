<script lang="ts">
  import { onMount } from "svelte";
  import {
    initSearch,
    fullTextSearch,
    semanticSearch,
    isSemanticReady,
    isEmbedderLoading,
  } from "../lib/search";
  import type { SearchChunk } from "../lib/types";

  let { query = "" }: { query?: string } = $props();

  type Mode = "text" | "semantic";

  let inputValue = $state(query);
  let mode = $state<Mode>("text");
  let results = $state<SearchChunk[]>([]);
  let searching = $state(false);
  let modelLoading = $state(false);
  let debounceTimer: ReturnType<typeof setTimeout> | null = null;
  let initialized = $state(false);

  onMount(async () => {
    await initSearch();
    initialized = true;
    if (inputValue.trim()) {
      await runSearch(inputValue);
    }
  });

  function handleInput(e: Event) {
    inputValue = (e.target as HTMLInputElement).value;
    if (debounceTimer) clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => runSearch(inputValue), 300);
  }

  async function runSearch(q: string) {
    if (!q.trim()) {
      results = [];
      return;
    }
    searching = true;
    try {
      if (mode === "semantic") {
        if (!isSemanticReady()) {
          modelLoading = true;
        }
        results = await semanticSearch(q);
        modelLoading = isEmbedderLoading();
      } else {
        results = await fullTextSearch(q);
      }
    } catch (e) {
      console.error("[SearchBar] search error:", e);
      results = [];
    } finally {
      searching = false;
      modelLoading = isEmbedderLoading();
    }
  }

  function setMode(m: Mode) {
    mode = m;
    if (inputValue.trim()) {
      if (debounceTimer) clearTimeout(debounceTimer);
      runSearch(inputValue);
    }
  }

  function navigateToResult(chunk: SearchChunk) {
    window.location.hash = `/session/${chunk.session_id}?highlight=${chunk.turn_index}`;
  }

  function displayLabel(chunk: SearchChunk): string {
    if (chunk.session_title) return chunk.session_title;
    if (chunk.session_slug) return chunk.session_slug;
    return chunk.session_id.slice(0, 8) + "…";
  }

  let showResults = $derived(inputValue.trim().length > 0);
</script>

<div class="search-box">
  <div class="search-input-row">
    <svg class="search-icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <circle cx="11" cy="11" r="8"/>
      <line x1="21" y1="21" x2="16.65" y2="16.65"/>
    </svg>
    <input
      type="search"
      placeholder="Search conversations..."
      value={inputValue}
      oninput={handleInput}
      aria-label="Search conversations"
    />
    <div class="mode-switch" role="radiogroup" aria-label="Search mode">
      <button
        class:active={mode === "text"}
        onclick={() => setMode("text")}
        role="radio"
        aria-checked={mode === "text"}
      >Text</button>
      <button
        class:active={mode === "semantic"}
        onclick={() => setMode("semantic")}
        role="radio"
        aria-checked={mode === "semantic"}
      >Semantic</button>
    </div>
  </div>
</div>

{#if showResults}
  <div class="search-results" aria-live="polite">
    {#if searching}
      <p class="search-status" aria-busy="true">
        {#if modelLoading}
          Loading embedding model...
        {:else}
          Searching...
        {/if}
      </p>
    {:else if results.length === 0}
      <p class="search-status">No results for "{inputValue}"</p>
    {:else}
      <p class="search-status">
        {results.length} result{results.length === 1 ? "" : "s"}
        &middot; {mode === "semantic" ? "semantic" : "full-text"}
      </p>
      {#each results as chunk (chunk.id)}
        <div
          class="search-result"
          role="button"
          tabindex="0"
          onclick={() => navigateToResult(chunk)}
          onkeydown={(e) => e.key === "Enter" && navigateToResult(chunk)}
        >
          <strong>{displayLabel(chunk)}</strong>
          <span class="result-turn">turn {chunk.turn_index}</span>
          <p class="result-preview">{chunk.preview}</p>
        </div>
      {/each}
    {/if}
  </div>
{/if}

<style>
  .search-box {
    margin-bottom: 0.25rem;
  }

  .search-input-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    background: var(--pico-card-background-color);
    border: 1px solid var(--pico-muted-border-color);
    border-radius: var(--pico-border-radius);
    padding: 0.4rem 0.65rem;
    transition: border-color 0.15s;
  }

  .search-input-row:focus-within {
    border-color: var(--pico-primary);
  }

  .search-icon {
    color: var(--pico-muted-color);
    flex-shrink: 0;
  }

  .search-input-row input[type="search"] {
    all: unset;
    flex: 1;
    font-size: 0.85rem;
    color: var(--pico-color);
    min-width: 0;
  }

  .search-input-row input[type="search"]::placeholder {
    color: var(--pico-muted-color);
  }

  /* Hide the default search cancel button */
  .search-input-row input[type="search"]::-webkit-search-cancel-button {
    -webkit-appearance: none;
  }

  .mode-switch {
    display: flex;
    background: color-mix(in srgb, var(--pico-muted-color) 10%, transparent);
    border-radius: 5px;
    padding: 2px;
    flex-shrink: 0;
  }

  .mode-switch button {
    all: unset;
    cursor: pointer;
    font-size: 0.72rem;
    font-weight: 500;
    padding: 0.2rem 0.55rem;
    border-radius: 4px;
    color: var(--pico-muted-color);
    transition: color 0.15s, background 0.15s;
    white-space: nowrap;
  }

  .mode-switch button.active {
    background: var(--pico-background-color);
    color: var(--pico-color);
    box-shadow: 0 1px 2px rgba(0, 0, 0, 0.15);
  }

  .mode-switch button:not(.active):hover {
    color: var(--pico-color);
  }

  .search-status {
    font-size: 0.78rem;
    color: var(--pico-muted-color);
    margin: 0.5rem 0;
  }

  .search-result {
    padding: 0.5rem 0.6rem;
    border-bottom: 1px solid var(--pico-muted-border-color);
    cursor: pointer;
    border-radius: var(--pico-border-radius);
    transition: background 0.15s;
  }

  .search-result:hover {
    background: var(--pico-card-background-color);
  }

  .search-result strong {
    font-size: 0.82rem;
  }

  .result-turn {
    font-size: 0.7rem;
    color: var(--pico-muted-color);
    margin-left: 0.4rem;
  }

  .result-preview {
    margin: 0.2rem 0 0;
    font-size: 0.78rem;
    color: var(--pico-muted-color);
    line-height: 1.4;
  }
</style>
