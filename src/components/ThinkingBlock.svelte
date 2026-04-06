<script lang="ts">
  // Placeholder — implemented in feat/ui-conversation
  let { content }: { content: string } = $props();
</script>

<details class="thinking-block">
  <summary>Thinking ({content.length} chars)</summary>
  <pre>{content}</pre>
</details>
