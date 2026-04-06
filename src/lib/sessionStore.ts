import { writable } from "svelte/store";
import type { SessionMeta } from "./types";

export const currentSession = writable<SessionMeta | null>(null);
