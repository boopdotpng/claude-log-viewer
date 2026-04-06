import type { Route } from "./types";

export function parseRoute(): Route {
  const hash = window.location.hash.slice(1);
  if (hash.startsWith("/session/")) {
    return { page: "session", id: hash.slice(9).split("?")[0] };
  }
  if (hash.startsWith("/search?")) {
    const params = new URLSearchParams(hash.slice(8));
    return { page: "search", query: params.get("q") ?? "" };
  }
  return { page: "home" };
}

export function navigate(path: string) {
  window.location.hash = path;
}

export function onRouteChange(callback: (route: Route) => void): () => void {
  const handler = () => callback(parseRoute());
  window.addEventListener("hashchange", handler);
  return () => window.removeEventListener("hashchange", handler);
}
