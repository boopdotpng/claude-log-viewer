<script lang="ts">
  let { content }: { content: string } = $props();

  const charCount = $derived(content.length.toLocaleString("en-US"));
</script>

<details class="thinking-block">
  <summary>Thinking ({charCount} chars)</summary>
  <pre>{content}</pre>
</details>
