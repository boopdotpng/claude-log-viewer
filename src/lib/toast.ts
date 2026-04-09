import { writable } from "svelte/store";

export const toastMessage = writable<string | null>(null);

let timer: ReturnType<typeof setTimeout> | null = null;

export function showToast(msg: string, duration = 2000) {
  if (timer) clearTimeout(timer);
  toastMessage.set(msg);
  timer = setTimeout(() => toastMessage.set(null), duration);
}

export async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      return true;
    }
    // fallback for non-secure contexts
    const el = document.createElement("textarea");
    el.value = text;
    el.style.position = "fixed";
    el.style.opacity = "0";
    document.body.appendChild(el);
    el.focus();
    el.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(el);
    return ok;
  } catch {
    return false;
  }
}
