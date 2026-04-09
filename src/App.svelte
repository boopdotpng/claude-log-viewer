<script lang="ts">
  import { onMount } from "svelte";
  import { parseRoute, onRouteChange } from "./lib/router";
  import type { Route } from "./lib/types";
  import { currentSession } from "./lib/sessionStore";
  import { formatDuration, formatTokenCount } from "./lib/format";
  import SessionList from "./components/SessionList.svelte";
  import ConversationView from "./components/ConversationView.svelte";
  import Toast from "./components/Toast.svelte";

  let route: Route = $state(parseRoute());
  let sessionMeta = $state<import("./lib/types").SessionMeta | null>(null);
  let homeTotalUsage = $state<import("./lib/types").Usage | null>(null);

  onMount(() => {
    const unsubRoute = onRouteChange((r) => (route = r));
    const unsubSession = currentSession.subscribe((v) => (sessionMeta = v));
    return () => { unsubRoute(); unsubSession(); };
  });

  const sessionTitle = $derived(
    sessionMeta ? (sessionMeta.title ?? sessionMeta.slug ?? sessionMeta.id.slice(0, 8) + "…") : null
  );

  const sessionStats = $derived(
    sessionMeta
      ? [
          `${sessionMeta.turn_count} messages`,
          formatDuration(sessionMeta.start_ts, sessionMeta.end_ts),
        ].filter(Boolean).join(" · ")
      : null
  );

  const sessionTokens = $derived(
    sessionMeta?.usage
      ? [
          `${formatTokenCount(sessionMeta.usage.input_tokens ?? 0)} in`,
          `${formatTokenCount(sessionMeta.usage.output_tokens ?? 0)} out`,
          `${formatTokenCount(sessionMeta.usage.cache_read_input_tokens ?? 0)} cache read`,
          `${formatTokenCount(sessionMeta.usage.cache_creation_input_tokens ?? 0)} cache write`,
        ].join(" | ")
      : null
  );

  const homeTotalTokens = $derived(
    homeTotalUsage
      ? [
          `${formatTokenCount(homeTotalUsage.input_tokens)} in`,
          `${formatTokenCount(homeTotalUsage.output_tokens)} out`,
          `${formatTokenCount(homeTotalUsage.cache_read_input_tokens)} cache read`,
          `${formatTokenCount(homeTotalUsage.cache_creation_input_tokens)} cache write`,
        ].join(" | ")
      : null
  );
</script>

<Toast />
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
      {#if sessionTokens}
        <span class="session-nav-tokens">{sessionTokens}</span>
      {/if}
    </header>
    <ConversationView sessionId={route.id} />
  {:else}
    <header class="header-home">
      <h1><a href="#/" style="text-decoration: none; color: inherit;">Claude Log Viewer</a></h1>
      {#if homeTotalTokens}
        <span class="session-nav-tokens">{homeTotalTokens}</span>
      {/if}
    </header>
    <SessionList searchQuery={route.page === "search" ? route.query : ""} bind:totalUsage={homeTotalUsage} />
  {/if}
</div>
