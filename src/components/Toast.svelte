<script lang="ts">
  import { toastMessage } from "../lib/toast";
</script>

{#if $toastMessage}
  <div class="toast">{$toastMessage}</div>
{/if}

<style>
  .toast {
    position: fixed;
    bottom: 1.5rem;
    left: 50%;
    transform: translateX(-50%);
    background: var(--pico-contrast-background, #1a1a1a);
    color: var(--pico-contrast, #fff);
    padding: 0.5rem 1rem;
    border-radius: 6px;
    font-size: 0.8rem;
    pointer-events: none;
    z-index: 9999;
    white-space: nowrap;
    box-shadow: 0 2px 10px rgba(0,0,0,0.3);
    animation: fadein 0.15s ease;
  }

  @keyframes fadein {
    from { opacity: 0; transform: translateX(-50%) translateY(6px); }
    to   { opacity: 1; transform: translateX(-50%) translateY(0); }
  }
</style>
