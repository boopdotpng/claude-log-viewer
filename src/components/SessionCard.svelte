<script lang="ts">
  import type { SessionMeta } from "../lib/types";
  import { navigate } from "../lib/router";
  import { formatDuration } from "../lib/format";
  import { copyToClipboard, showToast } from "../lib/toast";

  let {
    session,
    isDeleting = false,
    onDelete,
  }: {
    session: SessionMeta;
    isDeleting?: boolean;
    onDelete?: (session: SessionMeta) => void | Promise<void>;
  } = $props();

  const title = $derived(
    session.title ?? session.slug ?? session.id.slice(0, 8) + "…"
  );

  function inferSource(meta: SessionMeta): "claude" | "codex" {
    if (meta.source === "claude" || meta.source === "codex") return meta.source;
    return meta.resume_cmd.includes("codex resume") ? "codex" : "claude";
  }

  const source = $derived(inferSource(session));
  const sourceLabel = $derived(source === "codex" ? "Codex" : "Claude");

  const computerEmoji: Record<string, string> = {
    tens: "🖥️",
    mac: "🍎",
    wsl: "🐧",
    fractal: "🔷",
  };

  const computerIcon = $derived(
    session.computer ? (computerEmoji[session.computer] ?? session.computer) : null
  );

  const shortDate = $derived(
    new Date(session.start_ts).toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      hour: "numeric",
      minute: "2-digit",
    })
  );

  const duration = $derived(formatDuration(session.start_ts, session.end_ts));

  let copied = $state(false);

  function handleCardClick() {
    if (isDeleting) return;
    navigate(`/session/${session.id}`);
  }

  async function handleCopy(e: MouseEvent | KeyboardEvent) {
    e.stopPropagation();
    const ok = await copyToClipboard(session.resume_cmd);
    if (ok) {
      copied = true;
      setTimeout(() => (copied = false), 1500);
      showToast("Copied to clipboard!");
    } else {
      showToast("Failed to copy");
    }
  }

  async function handleDelete(e: MouseEvent | KeyboardEvent) {
    e.stopPropagation();
    if (isDeleting || !onDelete) return;
    await onDelete(session);
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_to_interactive_role -->
<article
  class="grid-card"
  onclick={handleCardClick}
  role="button"
  tabindex="0"
  onkeydown={(e) => e.key === "Enter" && handleCardClick()}
>
  <div class="grid-card-top">
    <div class="grid-card-heading">
      <h3 class="grid-card-title">{title}</h3>
      <span class="session-source-badge" class:codex={source === "codex"}>
        {sourceLabel}
      </span>
    </div>
    <div class="grid-card-actions">
      {#if computerIcon}
        <span class="computer-emoji" title={session.computer}>{computerIcon}</span>
      {/if}
      <button
        type="button"
        class="grid-icon-btn grid-delete-btn"
        onclick={handleDelete}
        title="Delete conversation"
        aria-label="Delete conversation"
        disabled={isDeleting}
      >
        {#if isDeleting}
          <span class="grid-delete-label">Deleting...</span>
        {:else}
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
            <path d="M3 6h18" />
            <path d="M8 6V4h8v2" />
            <path d="M19 6l-1 14H6L5 6" />
            <path d="M10 11v6" />
            <path d="M14 11v6" />
          </svg>
        {/if}
      </button>
    </div>
  </div>

  {#if session.summary}
    <p class="card-summary">{session.summary}</p>
  {/if}

  <button
    type="button"
    class="card-resume-row"
    class:copied
    onclick={handleCopy}
    title={session.resume_cmd}
  >
    {#if copied}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
      copied!
    {:else}
      <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2" ry="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
      resume cmd
    {/if}
  </button>

  <div class="grid-card-footer">
    <span class="grid-card-date">{shortDate}</span>
    {#if duration}
      <span class="grid-card-dot"></span>
      <span class="grid-card-duration">{duration}</span>
    {/if}
    <span class="grid-card-dot"></span>
    <span class="grid-card-turns">{session.turn_count} messages</span>
  </div>
</article>
