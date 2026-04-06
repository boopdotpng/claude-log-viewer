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

  // Filter / sort controls
  // localSearch tracks the text input; synced from searchQuery prop when it changes.
  let localSearch = $state("");
  let sortBy = $state<"date" | "project" | "turns">("date");
  let filterProject = $state("all");

  // When the route-level searchQuery prop changes (e.g. navigating to /search?q=foo),
  // push it into localSearch so the input reflects it.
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

<div>
  <SearchBar query={searchQuery} />

  <hr style="margin: 1rem 0;" />

  <div class="search-bar">
    <input
      type="search"
      placeholder="Filter by slug, path, project…"
      bind:value={localSearch}
    />
  </div>

  <div class="filters">
    <label for="sort-by" style="margin:0; white-space: nowrap;">Sort by:</label>
    <select id="sort-by" bind:value={sortBy}>
      <option value="date">Newest first</option>
      <option value="project">Project name</option>
      <option value="turns">Turn count</option>
    </select>

    <label for="filter-project" style="margin:0; white-space: nowrap;">Project:</label>
    <select id="filter-project" bind:value={filterProject}>
      {#each projects as proj}
        <option value={proj}>
          {proj === "all" ? "All projects" : decodeProject(proj)}
        </option>
      {/each}
    </select>

    <small style="color: var(--pico-muted-color); margin-left: auto;">
      {filtered().length} session{filtered().length !== 1 ? "s" : ""}
    </small>
  </div>

  {#if loading}
    <p aria-busy="true">Loading sessions…</p>
  {:else if error}
    <p style="color: var(--pico-del-color);">Error loading sessions: {error}</p>
  {:else if filtered().length === 0}
    <p style="color: var(--pico-muted-color);">No sessions match your filters.</p>
  {:else}
    <div class="session-grid">
      {#each filtered() as session (session.id)}
        <SessionCard {session} />
      {/each}
    </div>
  {/if}
</div>
