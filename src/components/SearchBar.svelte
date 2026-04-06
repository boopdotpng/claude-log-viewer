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
    // Run initial search if query was provided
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

  function toggleMode() {
    mode = mode === "text" ? "semantic" : "text";
    if (inputValue.trim()) {
      if (debounceTimer) clearTimeout(debounceTimer);
      runSearch(inputValue);
    }
  }

  function navigateToResult(chunk: SearchChunk) {
    window.location.hash = `/session/${chunk.session_id}?highlight=${chunk.turn_index}`;
  }

  function displayLabel(chunk: SearchChunk): string {
    if (chunk.session_slug) return chunk.session_slug;
    // Truncate UUID to first 8 chars
    return chunk.session_id.slice(0, 8) + "…";
  }

  let showResults = $derived(inputValue.trim().length > 0);
</script>

<div class="search-bar">
  <input
    type="search"
    placeholder="Search conversations…"
    value={inputValue}
    oninput={handleInput}
    aria-label="Search conversations"
  />
  <button
    class="mode-toggle secondary"
    onclick={toggleMode}
    title="Toggle search mode"
    aria-pressed={mode === "semantic"}
  >
    {mode === "text" ? "Text" : "Semantic"}
  </button>
</div>

{#if showResults}
  <div class="search-results" aria-live="polite">
    {#if searching}
      <p aria-busy="true">
        {#if modelLoading}
          Loading embedding model… (first run may take a moment)
        {:else}
          Searching…
        {/if}
      </p>
    {:else if results.length === 0}
      <p class="secondary">No results for "{inputValue}".</p>
    {:else}
      <p class="secondary" style="font-size: 0.85rem; margin-bottom: 0.5rem;">
        {results.length} result{results.length === 1 ? "" : "s"}
        ({mode === "semantic" ? "semantic" : "full-text"})
      </p>
      {#each results as chunk (chunk.id)}
        <div
          class="search-result"
          role="button"
          tabindex="0"
          onclick={() => navigateToResult(chunk)}
          onkeydown={(e) => e.key === "Enter" && navigateToResult(chunk)}
        >
          <strong style="font-size: 0.9rem;">
            {displayLabel(chunk)}
          </strong>
          <span
            style="font-size: 0.75rem; color: var(--pico-muted-color); margin-left: 0.5rem;"
          >
            turn {chunk.turn_index}
          </span>
          <p style="margin: 0.25rem 0 0; font-size: 0.85rem; color: var(--pico-muted-color);">
            {chunk.preview}
          </p>
        </div>
      {/each}
    {/if}
  </div>
{/if}
