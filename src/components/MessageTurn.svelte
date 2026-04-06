<script lang="ts">
  // Placeholder — implemented in feat/ui-conversation
  import type { Turn } from "../lib/types";
  let { turn, highlighted = false }: { turn: Turn; highlighted?: boolean } = $props();
</script>

<div class="turn" class:highlighted>{turn.user_text ?? "(no user text)"}</div>
