<script lang="ts">
  import { onMount } from "svelte";
  import { parseRoute, onRouteChange } from "./lib/router";
  import type { Route } from "./lib/types";
  import { currentSession } from "./lib/sessionStore";
  import { formatDuration } from "./lib/format";
  import SessionList from "./components/SessionList.svelte";
  import ConversationView from "./components/ConversationView.svelte";

  let route: Route = $state(parseRoute());
  let sessionMeta = $state<import("./lib/types").SessionMeta | null>(null);

  onMount(() => {
    const unsubRoute = onRouteChange((r) => (route = r));
    const unsubSession = currentSession.subscribe((v) => (sessionMeta = v));
    return () => { unsubRoute(); unsubSession(); };
  });

  const sessionTitle = $derived(
    sessionMeta ? (sessionMeta.slug ?? sessionMeta.id.slice(0, 8) + "…") : null
  );

  const sessionStats = $derived(
    sessionMeta
      ? `${sessionMeta.turn_count}t · ${formatDuration(sessionMeta.start_ts, sessionMeta.end_ts)}`
      : null
  );
</script>

<div class="container">
  {#if route.page === "session"}
    <header class="header-session">
      <a href="#/" class="back-arrow" title="Back to sessions">&larr;</a>
      {#if sessionTitle}
        <h1 class="session-nav-title">{sessionTitle}</h1>
      {/if}
      {#if sessionStats}
        <span class="session-nav-stats">{sessionStats}</span>
      {/if}
    </header>
    <ConversationView sessionId={route.id} />
  {:else}
    <header class="header-home">
      <h1><a href="#/" style="text-decoration: none; color: inherit;">Claude Log Viewer</a></h1>
    </header>
    <SessionList searchQuery={route.page === "search" ? route.query : ""} />
  {/if}
</div>
