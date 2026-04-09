export function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDuration(startIso: string, endIso: string): string | null {
  const ms = new Date(endIso).getTime() - new Date(startIso).getTime();
  const mins = Math.floor(ms / 60000);
  if (mins === 0) return null;
  if (mins < 60) return `${mins}m`;
  const hours = Math.floor(mins / 60);
  const rem = mins % 60;
  return `${hours}h ${rem}m`;
}

export function decodeProject(encoded: string): string {
  return encoded.replace(/^-/, "/").replace(/-/g, "/");
}

export function formatTokenCount(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${Math.round(n / 1_000)}K`;
  return String(n);
}

export function toolColor(name: string): string {
  const colors: Record<string, string> = {
    Bash: "#e8a838",
    Read: "#5b9bd5",
    Write: "#70ad47",
    Edit: "#c9c94e",
    Glob: "#9b59b6",
    Grep: "#a364d9",
    Agent: "#e74c3c",
  };
  return colors[name] ?? "#888";
}
