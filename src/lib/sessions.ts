export type SessionUsage = {
  input_tokens: number;
  output_tokens: number;
  cache_read_input_tokens: number;
  cache_creation_input_tokens: number;
};

export function parseSessionDate(value: string): Date | null {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function getSessionYear(value: string): string {
  return value.slice(0, 4) || "unknown";
}

export function getActiveTokenTotal(usage: SessionUsage): number {
  return usage.input_tokens + usage.output_tokens;
}

export function getTrackedTokenTotal(usage: SessionUsage): number {
  return (
    usage.input_tokens +
    usage.output_tokens +
    usage.cache_read_input_tokens +
    usage.cache_creation_input_tokens
  );
}

export function normalizeModelName(model: string | undefined): string {
  const value = (model || "").trim();
  return value.replace(/^claude-(opus|sonnet)-(\d+)-(\d+)$/i, (_, family, major, minor) =>
    `claude-${family.toLowerCase()}-${major}.${minor}`
  );
}

export function formatInteger(value: number): string {
  return new Intl.NumberFormat("en-US").format(value);
}

export function formatCompactNumber(value: number): string {
  return new Intl.NumberFormat("en-US", {
    notation: "compact",
    maximumFractionDigits: value >= 1_000_000 ? 1 : 0,
  }).format(value);
}

export function formatSessionDate(value: string): string {
  const parsed = parseSessionDate(value);
  if (!parsed) {
    return value;
  }
  return parsed.toLocaleDateString("en-US", {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export function getSessionDurationMs(start: string, end: string): number {
  const startDate = parseSessionDate(start);
  const endDate = parseSessionDate(end);
  if (!startDate || !endDate) {
    return 0;
  }
  return Math.max(0, endDate.getTime() - startDate.getTime());
}

export function formatDuration(ms: number): string {
  if (ms < 1000) {
    return "";
  }

  const totalSeconds = Math.round(ms / 1000);
  if (totalSeconds < 60) {
    return `${totalSeconds}s`;
  }

  const totalMinutes = Math.round(totalSeconds / 60);
  if (totalMinutes < 60) {
    return `${totalMinutes}m`;
  }

  const totalHours = Math.floor(totalMinutes / 60);
  if (totalHours < 24) {
    const minutes = totalMinutes % 60;
    return minutes > 0 ? `${totalHours}h ${minutes}m` : `${totalHours}h`;
  }

  const days = Math.floor(totalHours / 24);
  const hours = totalHours % 24;
  return hours > 0 ? `${days}d ${hours}h` : `${days}d`;
}

export function summarizePath(value: string): string {
  if (!value) {
    return "";
  }

  const parts = value.split("/").filter(Boolean);
  if (parts.length <= 4) {
    return value;
  }

  return `/${parts.slice(-4).join("/")}`;
}
