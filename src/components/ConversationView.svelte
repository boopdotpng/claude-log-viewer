<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import type { Session } from "../lib/types";
  import { formatDate } from "../lib/format";
  import { currentSession } from "../lib/sessionStore";
  import MessageTurn from "./MessageTurn.svelte";

  let { sessionId }: { sessionId: string } = $props();

  let session: Session | null = $state(null);
  let error: string | null = $state(null);
  let loading = $state(true);
  let copied = $state(false);

  // Parse ?highlight=N from the hash query string
  function getHighlightIndex(): number | null {
    const hash = window.location.hash;
    const qIndex = hash.indexOf("?");
    if (qIndex === -1) return null;
    const params = new URLSearchParams(hash.slice(qIndex + 1));
    const val = params.get("highlight");
    if (val === null) return null;
    const n = parseInt(val, 10);
    return isNaN(n) ? null : n;
  }

  let highlightIndex: number | null = $state(getHighlightIndex());
  let turnElements: Record<number, HTMLElement> = {};

  $effect(() => {
    highlightIndex = getHighlightIndex();
  });

  $effect(() => {
    loading = true;
    error = null;
    session = null;
    currentSession.set(null);

    fetch(`./data/sessions/${sessionId}.json`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data: Session) => {
        session = data;
        currentSession.set(data.meta);
        loading = false;
        if (highlightIndex !== null) {
          const idx = highlightIndex;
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

  onDestroy(() => {
    currentSession.set(null);
  });

  function copyResume() {
    if (!session) return;
    navigator.clipboard.writeText(session.meta.resume_cmd).then(() => {
      copied = true;
      setTimeout(() => (copied = false), 1500);
    });
  }
</script>

{#if loading}
  <p aria-busy="true">Loading session…</p>
{:else if error}
  <p class="error">Failed to load session: {error}</p>
{:else if session}
  <div class="session-meta-bar">
    <span title="Working directory">{session.meta.cwd}</span>
    <span class="meta-sep">&middot;</span>
    <span title="Start time">{formatDate(session.meta.start_ts)}</span>
    <span class="meta-sep">&middot;</span>
    <span title="Model">{session.meta.model}</span>
    {#if session.meta.git_branch}
      <span class="meta-sep">&middot;</span>
      <span title="Branch">{session.meta.git_branch}</span>
    {/if}
    <span class="meta-sep">&middot;</span>
    <button
      type="button"
      class="resume-copy-btn"
      class:copied
      onclick={copyResume}
      title="Copy resume command"
    >
      {#if copied}copied!{:else}resume cmd{/if}
    </button>
  </div>

  <div class="turns">
    {#each session.turns as turn (turn.index)}
      <div bind:this={turnElements[turn.index]}>
        <MessageTurn {turn} highlighted={highlightIndex === turn.index} />
      </div>
    {/each}
  </div>
{/if}
