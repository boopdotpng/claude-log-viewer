<script lang="ts">
  import { marked } from "marked";
  import type { Turn } from "../lib/types";
  import ThinkingBlock from "./ThinkingBlock.svelte";
  import ToolChip from "./ToolChip.svelte";
  import SubagentBlock from "./SubagentBlock.svelte";

  marked.setOptions({ breaks: true });

  let { turn, highlighted = false }: { turn: Turn; highlighted?: boolean } = $props();

  const renderedUserText = $derived(
    turn.user_text ? marked(turn.user_text) as string : null
  );
</script>

<div class="turn" class:highlighted>
  {#if renderedUserText}
    <div class="user-message">
      {@html renderedUserText}
    </div>
  {/if}

  {#if turn.blocks.length > 0}
    <div class="assistant-response">
      {#each turn.blocks as block}
        {#if block.type === "thinking"}
          <ThinkingBlock content={block.content} />
        {:else if block.type === "text"}
          {@html marked(block.content) as string}
        {:else if block.type === "tool_use"}
          <ToolChip name={block.name} summary={block.summary} />
        {:else if block.type === "subagent"}
          <SubagentBlock
            description={block.description}
            agentType={block.agent_type}
            finalOutput={block.final_output}
          />
        {/if}
      {/each}
    </div>
  {/if}
</div>
