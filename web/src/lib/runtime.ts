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
  return base ? new URL(path, base).toString() : path;
}

export function resetSessionToken(): void {
  sessionTokenOverride = undefined;
}
