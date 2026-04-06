<script lang="ts">
  // Placeholder — implemented in feat/search
  let { query = "", onSearch }: {
    query?: string;
    onSearch?: (q: string, mode: "text" | "semantic") => void;
  } = $props();
</script>

<div class="search-bar">
  <input type="search" placeholder="Search conversations..." value={query} />
</div>
