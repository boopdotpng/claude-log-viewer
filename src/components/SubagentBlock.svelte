<script lang="ts">
  import { marked } from "marked";

  marked.setOptions({ breaks: true });

  let { description, agentType, finalOutput }: {
    description: string;
    agentType: string;
    finalOutput: string | null;
  } = $props();

  const renderedOutput = $derived(
    finalOutput ? marked(finalOutput) as string : null
  );
</script>

<details class="subagent-block">
  <summary>Subagent: {description} [{agentType}]</summary>
  {#if renderedOutput}
    <div class="subagent-output">{@html renderedOutput}</div>
  {:else}
    <em>No output captured</em>
  {/if}
</details>
