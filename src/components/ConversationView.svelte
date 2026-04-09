<script lang="ts">
  import { onMount, onDestroy } from "svelte";
  import type { Session } from "../lib/types";
  import { formatDate } from "../lib/format";
  import { currentSession } from "../lib/sessionStore";
  import MessageTurn from "./MessageTurn.svelte";
  import { copyToClipboard, showToast } from "../lib/toast";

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

  async function copyResume() {
    if (!session) return;
    const ok = await copyToClipboard(session.meta.resume_cmd);
    if (ok) {
      copied = true;
      setTimeout(() => (copied = false), 1500);
      showToast("Copied to clipboard!");
    } else {
      showToast("Failed to copy");
    }
  }
</script>

{#if loading}
  <p aria-busy="true">Loading session…</p>
{:else if error}
  <p class="error">Failed to load session: {error}</p>
{:else if session}
  <div class="session-meta-bar">
    <span title="Start time">{formatDate(session.meta.start_ts)}</span>
    <span class="meta-sep">&middot;</span>
    <button
      type="button"
      class="resume-copy-btn"
      class:copied
      onclick={copyResume}
      title={session.meta.resume_cmd}
    >
      {#if copied}
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
        copied!
      {:else}
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
        resume cmd
      {/if}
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
