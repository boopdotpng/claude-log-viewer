<script lang="ts">
  import { onMount } from "svelte";
  import { parseRoute, onRouteChange } from "./lib/router";
  import type { Route } from "./lib/types";
  import SessionList from "./components/SessionList.svelte";
  import ConversationView from "./components/ConversationView.svelte";

  let route: Route = $state(parseRoute());

  onMount(() => {
    return onRouteChange((r) => (route = r));
  });
</script>

<div class="container">
  <header>
    <h1><a href="#/" style="text-decoration: none; color: inherit;">Claude Log Viewer</a></h1>
  </header>

  {#if route.page === "home" || route.page === "search"}
    <SessionList searchQuery={route.page === "search" ? route.query : ""} />
  {:else if route.page === "session"}
    <ConversationView sessionId={route.id} />
  {/if}
</div>
