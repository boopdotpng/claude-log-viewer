<script lang="ts">
  // Placeholder — implemented in feat/ui-sessions
  import type { SessionMeta } from "../lib/types";
  let { session }: { session: SessionMeta } = $props();
</script>

<div class="session-card">{session.id}</div>
