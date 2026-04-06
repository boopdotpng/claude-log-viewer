<script lang="ts">
  // Placeholder — implemented in feat/ui-conversation
  import { toolColor } from "../lib/format";
  let { name, summary }: { name: string; summary: string } = $props();
</script>

<span class="tool-chip" style="--chip-color: {toolColor(name)}">
  <span class="tool-name">{name}</span>
  <span class="tool-summary">{summary}</span>
</span>
