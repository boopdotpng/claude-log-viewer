<script lang="ts">
  import type { SessionMeta } from "../lib/types";
  import { navigate } from "../lib/router";
  import { formatDate, formatDuration, decodeProject } from "../lib/format";

  let { session }: { session: SessionMeta } = $props();

  const title = $derived(
    session.slug ?? session.id.slice(0, 8) + "…"
  );

  const dateStart = $derived(formatDate(session.start_ts));
  const dateEnd = $derived(
    new Date(session.end_ts).toLocaleTimeString("en-US", {
      hour: "2-digit",
      minute: "2-digit",
    })
  );
  const duration = $derived(formatDuration(session.start_ts, session.end_ts));
  // projectPath is displayed via the cwd field directly; kept for potential future use
  const _projectPath = $derived(decodeProject(session.project));

  let copied = $state(false);

  function handleCardClick() {
    navigate(`/session/${session.id}`);
  }

  function handleResumeClick(e: MouseEvent | KeyboardEvent) {
    e.stopPropagation();
    navigator.clipboard.writeText(session.resume_cmd).then(() => {
      copied = true;
      setTimeout(() => (copied = false), 1500);
    });
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_to_interactive_role -->
<article
  class="session-card"
  onclick={handleCardClick}
  role="button"
  tabindex="0"
  onkeydown={(e) => e.key === "Enter" && handleCardClick()}
>
  <h3>{title}</h3>
  <div class="session-meta">
    <span title="Working directory">&#128193; {session.cwd}</span>
    <span title="Date range">
      &#128336; {dateStart} &rarr; {dateEnd}
      <small>({duration})</small>
    </span>
    {#if session.git_branch}
      <span title="Git branch">&#10135; {session.git_branch}</span>
    {/if}
    <span title="Model">{session.model}</span>
    <span title="Turn count">{session.turn_count} turns</span>
  </div>
  <div style="margin-top: 0.6rem; display: flex; align-items: center; gap: 0.5rem;">
    <button
      type="button"
      class="resume-cmd"
      onclick={handleResumeClick}
      title="Click to copy resume command"
      style="border: none; background: var(--pico-card-background-color);"
    >{session.resume_cmd}</button>
    {#if copied}
      <small style="color: var(--pico-primary);">copied!</small>
    {/if}
  </div>
</article>
