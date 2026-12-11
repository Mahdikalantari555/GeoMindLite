export type RuntimeMode = "web" | "desktop";

export interface RuntimeBootstrap {
  mode: RuntimeMode;
  apiBaseUrl?: string;
  sessionToken?: string;
  version?: string;
}

declare global {
  interface Window {
    __GEOMINDLITE_RUNTIME__?: RuntimeBootstrap;
  __TAURI__?: { core?: { invoke<T>(command: string): Promise<T> } };
  }
}

let sessionTokenOverride: string | null | undefined;

function bootstrap(): RuntimeBootstrap | undefined {
  return typeof window === "undefined" ? undefined : window.__GEOMINDLITE_RUNTIME__;
}

export function getRuntimeMode(): RuntimeMode {
  return bootstrap()?.mode ?? "web";
}

export function getSessionToken(): string | null {
  if (sessionTokenOverride !== undefined) return sessionTokenOverride;
  return bootstrap()?.sessionToken ?? null;
}

export function setSessionToken(token: string | null): void {
  // Deliberately memory-only: credentials must not survive an application launch.
  sessionTokenOverride = token;
}

export function apiUrl(path: string): string {
  const base = bootstrap()?.apiBaseUrl?.replace(/\/+$/, "");
  return base
    ? new URL(path, base).toString().replace(/%7B(z|x|y)%7D/gi, "{$1}")
    : path;
}

export function resetSessionToken(): void {
  sessionTokenOverride = undefined;
}

/** Attach the ephemeral bearer only to API resources fetched by MapLibre. */
export function mapRequest(url: string): { url: string; headers?: Record<string, string> } {
  const sessionToken = getSessionToken();
  if (!sessionToken) return { url };

  const apiBase = bootstrap()?.apiBaseUrl;
  const apiOrigin = apiBase
    ? new URL(apiBase).origin
    : typeof window !== "undefined"
      ? window.location.origin
      : "";
  if (!apiOrigin) return { url };

  const target = new URL(url, apiOrigin);
  if (target.origin === apiOrigin && target.pathname.startsWith("/api/")) {
    return { url, headers: { Authorization: `Bearer ${sessionToken}` } };
  }
  return { url };
}

/** Open the native folder picker exposed by the Tauri host. */
export async function pickWorkspaceFolder(): Promise<string | null> {
  if (getRuntimeMode() !== "desktop") return null;
  const invoke = bootstrap() && typeof window !== "undefined" ? window.__TAURI__?.core?.invoke : undefined;
  if (!invoke) throw new Error("The native folder picker is unavailable in this desktop runtime");
  return invoke<string | null>("pick_workspace_folder");
}
