<script lang="ts">
  import { onMount } from "svelte";
  import type { Session } from "../lib/types";
  import { formatDate, formatDuration } from "../lib/format";
  import MessageTurn from "./MessageTurn.svelte";

  let { sessionId }: { sessionId: string } = $props();

  let session: Session | null = $state(null);
  let error: string | null = $state(null);
  let loading = $state(true);

  // Parse ?highlight=N from the hash query string
  function getHighlightIndex(): number | null {
    const hash = window.location.hash; // e.g. "#/session/foo?highlight=3"
    const qIndex = hash.indexOf("?");
    if (qIndex === -1) return null;
    const params = new URLSearchParams(hash.slice(qIndex + 1));
    const val = params.get("highlight");
    if (val === null) return null;
    const n = parseInt(val, 10);
    return isNaN(n) ? null : n;
  }

  let highlightIndex: number | null = $state(getHighlightIndex());

  // Turn elements keyed by index for scroll-to
  let turnElements: Record<number, HTMLElement> = {};

  function registerTurn(index: number, el: HTMLElement | null) {
    if (el) turnElements[index] = el;
  }

  $effect(() => {
    // Re-parse highlight when sessionId changes (hash navigation)
    highlightIndex = getHighlightIndex();
  });

  $effect(() => {
    loading = true;
    error = null;
    session = null;

    fetch(`./data/sessions/${sessionId}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data: Session) => {
        session = data;
        loading = false;
        // Scroll to highlighted turn after render
        if (highlightIndex !== null) {
          const idx = highlightIndex;
          // Use a microtask to let Svelte flush the DOM
          setTimeout(() => {
            const el = turnElements[idx];
            if (el) el.scrollIntoView({ behavior: "smooth", block: "center" });
          }, 50);
        }
      })
      .catch((e: Error) => {
        error = e.message;
        loading = false;
      });
  });
</script>

{#if loading}
  <p aria-busy="true">Loading session…</p>
{:else if error}
  <p class="error">Failed to load session: {error}</p>
{:else if session}
  <nav>
    <a href="#/">&larr; Back to sessions</a>
  </nav>

  <header class="session-header">
    <h2>{session.meta.slug ?? session.meta.id}</h2>
    <div class="session-meta">
      <span title="Working directory">📁 {session.meta.cwd}</span>
      <span title="Start time">🕐 {formatDate(session.meta.start_ts)}</span>
      <span title="Duration">⏱ {formatDuration(session.meta.start_ts, session.meta.end_ts)}</span>
      <span title="Model">🤖 {session.meta.model}</span>
      {#if session.meta.git_branch}
        <span title="Branch">🌿 {session.meta.git_branch}</span>
      {/if}
      <span title="Turns">💬 {session.meta.turn_count} turns</span>
    </div>
    <div style="margin-top: 0.5rem">
      <small>Resume: </small>
      <code class="resume-cmd" title="Click to select">{session.meta.resume_cmd}</code>
    </div>
  </header>

  <div class="turns">
    {#each session.turns as turn (turn.index)}
      <div bind:this={turnElements[turn.index]}>
        <MessageTurn {turn} highlighted={highlightIndex === turn.index} />
      </div>
    {/each}
  </div>
{/if}
