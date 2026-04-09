<script lang="ts">
  import { onMount } from "svelte";
  import { showToast } from "../lib/toast";
  import type {
    DeleteSessionResult,
    SessionIndex,
    SessionMeta,
  } from "../lib/types";
  import { decodeProject } from "../lib/format";
  import { resetSearch } from "../lib/search";
  import SessionCard from "./SessionCard.svelte";
  import SearchBar from "./SearchBar.svelte";

  let { searchQuery = "", totalUsage = $bindable<import("../lib/types").Usage | null>(null) }: { searchQuery?: string; totalUsage?: import("../lib/types").Usage | null } = $props();

  let sessions = $state<SessionMeta[]>([]);
  let loading = $state(true);
  let error = $state<string | null>(null);

  let localSearch = $state("");
  let sortBy = $state<"date" | "project" | "turns">("date");
  let filterProject = $state("all");
  let filterComputer = $state("all");
  let searchMatchedIds = $state<Set<string> | null>(null);
  let searchInProgress = $state(false);
  let deletingIds = $state<Set<string>>(new Set());
  let generatedAt = $state<string | null>(null);

  $effect(() => {
    localSearch = searchQuery;
  });

  function setSessions(nextSessions: SessionMeta[]) {
    sessions = nextSessions;
    totalUsage = nextSessions.reduce(
      (acc, session) => {
        if (!session.usage) return acc;
        acc.input_tokens += session.usage.input_tokens;
        acc.output_tokens += session.usage.output_tokens;
        acc.cache_read_input_tokens += session.usage.cache_read_input_tokens;
        acc.cache_creation_input_tokens += session.usage.cache_creation_input_tokens;
        return acc;
      },
      {
        input_tokens: 0,
        output_tokens: 0,
        cache_read_input_tokens: 0,
        cache_creation_input_tokens: 0,
      }
    );
  }

  async function loadSessions(silent = false) {
    if (!silent) {
      loading = true;
      error = null;
    }

    try {
      const res = await fetch("./data/index.json", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data: SessionIndex = await res.json();
      if (generatedAt && data.generated_at !== generatedAt) {
        resetSearch();
        searchMatchedIds = null;
      }
      setSessions(data.sessions);
      generatedAt = data.generated_at;
      error = null;
    } catch (e) {
      if (!silent || sessions.length === 0) {
        error = String(e);
      }
    } finally {
      if (!silent) {
        loading = false;
      }
    }
  }

  function inferSource(meta: SessionMeta): "claude" | "codex" {
    if (meta.source === "claude" || meta.source === "codex") return meta.source;
    return meta.resume_cmd.includes("codex resume") ? "codex" : "claude";
  }

  async function handleDelete(session: SessionMeta) {
    const label = session.title ?? session.slug ?? session.id.slice(0, 8);
    const source = inferSource(session);
    const sourceLabel = source === "codex" ? "Codex" : "Claude";
    const target =
      source === "codex"
        ? "the local Codex session log"
        : session.computer
          ? `the ${session.computer} Claude source files`
          : "the Claude source files";

    const confirmed = window.confirm(
      `Delete ${sourceLabel} conversation "${label}"?\n\nThis permanently removes the conversation from ${target} and updates public/data so it disappears from the viewer.`
    );
    if (!confirmed) return;

    deletingIds = new Set(deletingIds).add(session.id);

    try {
      const res = await fetch("/api/sessions/delete", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          sessionId: session.id,
          computer: session.computer,
          source,
        }),
      });

      const payload = (await res.json()) as
        | ({ ok: true } & DeleteSessionResult)
        | { ok: false; error?: string };

      if (!res.ok || !payload.ok) {
        throw new Error(payload.ok ? "Delete failed" : payload.error ?? "Delete failed");
      }

      setSessions(sessions.filter((candidate) => candidate.id !== session.id));
      resetSearch();
      searchMatchedIds = null;

      await loadSessions(true);

      const sourceLocation =
        payload.source_kind === "import"
          ? payload.source_location.split("/").pop() ?? payload.source_location
          : payload.source === "codex"
            ? "local Codex logs"
            : "local source files";
      const semanticNote = payload.embeddings_reset
        ? " Semantic search embeddings were reset."
        : "";
      showToast(`Deleted from ${sourceLocation}.${semanticNote}`, 3500);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Delete failed";
      showToast(message, 3500);
    } finally {
      const nextDeleting = new Set(deletingIds);
      nextDeleting.delete(session.id);
      deletingIds = nextDeleting;
    }
  }

  onMount(() => {
    void loadSessions();
    const interval = window.setInterval(() => {
      void loadSessions(true);
    }, 5000);
    return () => window.clearInterval(interval);
  });

  const projects = $derived(
    ["all", ...new Set(sessions.map((s) => s.project))]
  );

  const computers = $derived(
    ["all", ...new Set(sessions.map((s) => s.computer).filter((c): c is string => !!c))]
  );

  const filtered = $derived(() => {
    const q = localSearch.trim().toLowerCase();
    let list = sessions.filter((s) => {
      if (filterProject !== "all" && s.project !== filterProject) return false;
      if (filterComputer !== "all" && s.computer !== filterComputer) return false;
      // If full-text/semantic search returned matches, filter to those sessions
      if (searchMatchedIds) return searchMatchedIds.has(s.id);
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
  <SearchBar query={searchQuery} bind:matchedSessionIds={searchMatchedIds} bind:searching={searchInProgress} />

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
    {#if computers.length > 1}
      <select bind:value={filterComputer}>
        {#each computers as comp}
          <option value={comp}>
            {comp === "all" ? "All computers" : comp}
          </option>
        {/each}
      </select>
    {/if}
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
      <SessionCard
        {session}
        isDeleting={deletingIds.has(session.id)}
        onDelete={handleDelete}
      />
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
