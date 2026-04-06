<script lang="ts">
  import type { SessionMeta } from "../lib/types";
  import { navigate } from "../lib/router";
  import { formatTokenCount } from "../lib/format";

  let { session }: { session: SessionMeta } = $props();

  const title = $derived(
    session.title ?? session.slug ?? session.id.slice(0, 8) + "…"
  );

  const truncatedCmd = $derived(
    session.resume_cmd.length > 60
      ? session.resume_cmd.slice(0, 60) + "…"
      : session.resume_cmd
  );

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
  class="session-card"
  onclick={handleCardClick}
  role="button"
  tabindex="0"
  onkeydown={(e) => e.key === "Enter" && handleCardClick()}
>
  <div class="card-header">
    <h3>{title}</h3>
    <span class="card-meta">{session.turn_count} turns</span>
    <button
      type="button"
      class="copy-btn"
      class:copied
      onclick={handleCopy}
      title="Copy resume command"
    >
      {#if copied}&#10003;{:else}&#9112;{/if}
    </button>
  </div>
  {#if session.summary}
    <p class="card-summary">{session.summary}</p>
  {/if}
  <div class="card-bottom">
    <code class="card-resume-cmd">{truncatedCmd}</code>
    {#if session.usage}
      <span class="card-tokens">
        <span title="Cache read">{formatTokenCount(session.usage.cache_read_input_tokens)} read</span>
        <span class="sep">/</span>
        <span title="Cache write">{formatTokenCount(session.usage.cache_creation_input_tokens)} write</span>
        <span class="sep">/</span>
        <span title="Input">{formatTokenCount(session.usage.input_tokens)} in</span>
        <span class="sep">/</span>
        <span title="Output">{formatTokenCount(session.usage.output_tokens)} out</span>
      </span>
    {/if}
  </div>
</article>
