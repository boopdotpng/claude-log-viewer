<script lang="ts">
  import type { SessionMeta } from "../lib/types";
  import { navigate } from "../lib/router";
  import { formatDuration, decodeProject } from "../lib/format";

  let { session }: { session: SessionMeta } = $props();

  const title = $derived(
    session.title ?? session.slug ?? session.id.slice(0, 8) + "…"
  );

  const shortDate = $derived(
    new Date(session.start_ts).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
    })
  );

  const duration = $derived(formatDuration(session.start_ts, session.end_ts));
  const project = $derived(decodeProject(session.project));

  let copied = $state(false);

  function handleCardClick() {
    navigate(`/session/${session.id}`);
  }

  function handleCopy(e: MouseEvent | KeyboardEvent) {
    e.stopPropagation();
    navigator.clipboard.writeText(session.resume_cmd).then(() => {
      copied = true;
      setTimeout(() => (copied = false), 1500);
    });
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
    <h3 class="grid-card-title">{title}</h3>
    <button
      type="button"
      class="grid-copy-btn"
      class:copied
      onclick={handleCopy}
      title="Copy resume command"
    >
      {#if copied}&#10003;{:else}&#9112;{/if}
    </button>
  </div>

  <span class="grid-card-project" title={session.cwd}>{project}</span>

  {#if session.git_branch}
    <span class="grid-card-branch" title="Git branch">&#10135; {session.git_branch}</span>
  {/if}

  <div class="grid-card-footer">
    <span class="grid-card-date">{shortDate}</span>
    <span class="grid-card-dot"></span>
    <span class="grid-card-duration">{duration}</span>
    <span class="grid-card-dot"></span>
    <span class="grid-card-turns">{session.turn_count} turns</span>
  </div>

  <span class="grid-card-model">{session.model}</span>
</article>
