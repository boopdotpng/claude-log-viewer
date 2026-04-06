<script lang="ts">
  // Placeholder — implemented in feat/ui-conversation
  let { description, agentType, finalOutput }: {
    description: string;
    agentType: string;
    finalOutput: string | null;
  } = $props();
</script>

<details class="subagent-block">
  <summary>Subagent: {description} [{agentType}]</summary>
  {#if finalOutput}
    <div class="subagent-output">{finalOutput}</div>
  {:else}
    <em>No output captured</em>
  {/if}
</details>
