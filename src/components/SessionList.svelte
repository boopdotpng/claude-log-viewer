<script lang="ts">
  import { onMount } from "svelte";
  import type { SessionIndex, SessionMeta } from "../lib/types";
  import { decodeProject } from "../lib/format";
  import SessionCard from "./SessionCard.svelte";
  import SearchBar from "./SearchBar.svelte";

  let { searchQuery = "" }: { searchQuery?: string } = $props();

  let sessions = $state<SessionMeta[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);

  let localSearch = $state("");
  let sortBy = $state<"date" | "project" | "turns">("date");
  let filterProject = $state("all");

  $effect(() => {
    localSearch = searchQuery;
  });

  onMount(async () => {
    try {
      const res = await fetch("./data/index.json");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: SessionIndex = await res.json();
      sessions = data.sessions;
    } catch (e) {
      error = String(e);
    } finally {
      loading = false;
    }
  });

  const projects = $derived(
    ["all", ...new Set(sessions.map((s) => s.project))]
  );

  const filtered = $derived(() => {
    const q = localSearch.trim().toLowerCase();
    let list = sessions.filter((s) => {
      if (filterProject !== "all" && s.project !== filterProject) return false;
      if (!q) return true;
      return (
        (s.title ?? "").toLowerCase().includes(q) ||
        (s.slug ?? "").toLowerCase().includes(q) ||
        s.cwd.toLowerCase().includes(q) ||
        s.project.toLowerCase().includes(q) ||
        s.id.toLowerCase().includes(q)
      );
    });

    if (sortBy === "date") {
      list = [...list].sort(
        (a, b) => new Date(b.start_ts).getTime() - new Date(a.start_ts).getTime()
      );
    } else if (sortBy === "project") {
      list = [...list].sort((a, b) => a.project.localeCompare(b.project));
    } else if (sortBy === "turns") {
      list = [...list].sort((a, b) => b.turn_count - a.turn_count);
    }
    return list;
  });
</script>

<div class="toolbar">
  <SearchBar query={searchQuery} />

  <div class="filter-row">
    <svg class="filter-icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
      <polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/>
    </svg>
    <input
      type="search"
      placeholder="Filter sessions..."
      bind:value={localSearch}
    />
    <select bind:value={sortBy}>
      <option value="date">Newest first</option>
      <option value="project">Project</option>
      <option value="turns">Most turns</option>
    </select>
    <select bind:value={filterProject}>
      {#each projects as proj}
        <option value={proj}>
          {proj === "all" ? "All projects" : decodeProject(proj)}
        </option>
      {/each}
    </select>
    <span class="count">
      {filtered().length} session{filtered().length !== 1 ? "s" : ""}
    </span>
  </div>
</div>

{#if loading}
  <p class="status-msg" aria-busy="true">Loading sessions...</p>
{:else if error}
  <p class="status-msg error">Error: {error}</p>
{:else if filtered().length === 0}
  <p class="status-msg">No sessions match your filters.</p>
{:else}
  <div class="session-grid">
    {#each filtered() as session (session.id)}
      <SessionCard {session} />
    {/each}
  </div>
{/if}

<style>
  .toolbar {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin-bottom: 1.25rem;
  }

  .filter-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    background: var(--pico-card-background-color);
    border: 1px solid var(--pico-muted-border-color);
    border-radius: var(--pico-border-radius);
    padding: 0.4rem 0.65rem;
    transition: border-color 0.15s;
  }

  .filter-row:focus-within {
    border-color: var(--pico-primary);
  }

  .filter-icon {
    color: var(--pico-muted-color);
    flex-shrink: 0;
  }

  .filter-row input[type="search"] {
    all: unset;
    flex: 1;
    font-size: 0.85rem;
    color: var(--pico-color);
    min-width: 0;
  }

  .filter-row input[type="search"]::placeholder {
    color: var(--pico-muted-color);
  }

  .filter-row input[type="search"]::-webkit-search-cancel-button {
    -webkit-appearance: none;
  }

  .filter-row select {
    all: unset;
    cursor: pointer;
    font-size: 0.72rem;
    font-weight: 500;
    padding: 0.2rem 0.45rem;
    border-radius: 4px;
    color: var(--pico-muted-color);
    background: color-mix(in srgb, var(--pico-muted-color) 10%, transparent);
    transition: color 0.15s;
  }

  .filter-row select:hover {
    color: var(--pico-color);
  }

  .count {
    font-size: 0.72rem;
    color: var(--pico-muted-color);
    white-space: nowrap;
    margin-left: auto;
  }

  .status-msg {
    font-size: 0.85rem;
    color: var(--pico-muted-color);
  }

  .status-msg.error {
    color: var(--pico-del-color);
  }
</style>
