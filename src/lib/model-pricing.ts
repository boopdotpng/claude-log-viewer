import type { SessionUsage } from "./sessions";
import { normalizeModelName } from "./sessions";

type ModelPrice = {
  input: number;
  output: number;
  cacheRead: number;
  cacheWrite: number;
};

const OPENAI_GPT_55_STANDARD = {
  input: 5,
  cacheRead: 0.5,
  cacheWrite: 5,
  output: 30,
};

const OPENAI_GPT_54_STANDARD = {
  input: 2.5,
  cacheRead: 0.25,
  cacheWrite: 2.5,
  output: 15,
};

const PRICE_BY_MODEL: Record<string, ModelPrice> = {
  "claude-fable-5": {
    input: 10,
    cacheRead: 1,
    cacheWrite: 12.5,
    output: 50,
  },
  "claude-opus-4.8": {
    input: 5,
    cacheRead: 0.5,
    cacheWrite: 6.25,
    output: 25,
  },
  "claude-opus-4.7": {
    input: 5,
    cacheRead: 0.5,
    cacheWrite: 6.25,
    output: 25,
  },
  "claude-opus-4.6": {
    input: 5,
    cacheRead: 0.5,
    cacheWrite: 6.25,
    output: 25,
  },
  "claude-opus-4.5": {
    input: 5,
    cacheRead: 0.5,
    cacheWrite: 6.25,
    output: 25,
  },
  "claude-sonnet-4.6": {
    input: 3,
    cacheRead: 0.3,
    cacheWrite: 3.75,
    output: 15,
  },
  "claude-sonnet-4.5": {
    input: 3,
    cacheRead: 0.3,
    cacheWrite: 3.75,
    output: 15,
  },
  "gpt-5.5": OPENAI_GPT_55_STANDARD,
  "gpt-5.4": OPENAI_GPT_54_STANDARD,
  "gpt-5.4-mini": {
    input: 0.75,
    cacheRead: 0.075,
    cacheWrite: 0.75,
    output: 4.5,
  },
  "gpt-5.3-codex": {
    input: 1.75,
    cacheRead: 0.175,
    cacheWrite: 1.75,
    output: 14,
  },
  "gpt-5.3-codex-spark": {
    input: 1.75,
    cacheRead: 0.175,
    cacheWrite: 1.75,
    output: 14,
  },
  "gpt-5.2": {
    input: 1.75,
    cacheRead: 0.175,
    cacheWrite: 1.75,
    output: 14,
  },
  "gpt-5.2-codex": {
    input: 1.75,
    cacheRead: 0.175,
    cacheWrite: 1.75,
    output: 14,
  },
  "gpt-5.1-codex-mini": {
    input: 0.25,
    cacheRead: 0.025,
    cacheWrite: 0.25,
    output: 2,
  },
  "glm-5.1": {
    input: 1.4,
    cacheRead: 0.26,
    cacheWrite: 1.4,
    output: 4.4,
  },
  "glm-5": {
    input: 1,
    cacheRead: 0.2,
    cacheWrite: 1,
    output: 3.2,
  },
  "glm-5v-turbo": {
    input: 1.2,
    cacheRead: 0.24,
    cacheWrite: 1.2,
    output: 4,
  },
  "mimo-v2-pro-free": {
    input: 2,
    cacheRead: 0.4,
    cacheWrite: 0,
    output: 6,
  },
  "qwen3-coder": {
    input: 1,
    cacheRead: 1,
    cacheWrite: 1,
    output: 5,
  },
  "qwen3.5-27b-q5_k_m": {
    input: 0.3,
    cacheRead: 0.3,
    cacheWrite: 0.3,
    output: 2.4,
  },
  "qwen3.6-35b-a3b-nvfp4.gguf": {
    input: 0.25,
    cacheRead: 0.25,
    cacheWrite: 0.25,
    output: 2,
  },
};

function pricingKey(model: string | undefined): string {
  return normalizeModelName(model).toLowerCase();
}

export function getModelPrice(model: string | undefined): ModelPrice | null {
  const key = pricingKey(model);
  if (!key) {
    return null;
  }

  return PRICE_BY_MODEL[key] ?? null;
}

export function estimateSessionCost(model: string | undefined, usage: SessionUsage): number {
  const price = getModelPrice(model);
  if (!price) {
    return 0;
  }

  return (
    (usage.input_tokens * price.input +
      usage.output_tokens * price.output +
      usage.cache_read_input_tokens * price.cacheRead +
      usage.cache_creation_input_tokens * price.cacheWrite) /
    1_000_000
  );
}

export function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: value >= 100 ? 0 : 2,
    maximumFractionDigits: value >= 100 ? 0 : 2,
  }).format(value);
}
