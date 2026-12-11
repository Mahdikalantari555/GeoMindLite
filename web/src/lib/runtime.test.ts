import { afterEach, describe, expect, it, vi } from "vitest";
import { apiUrl, getRuntimeMode, getSessionToken, resetSessionToken, setSessionToken } from "./runtime";

afterEach(() => {
  resetSessionToken();
  vi.unstubAllGlobals();
});

describe("runtime adapter", () => {
  it("defaults to same-origin browser mode", () => {
    vi.stubGlobal("window", {});
    expect(getRuntimeMode()).toBe("web");
    expect(apiUrl("/api/health")).toBe("/api/health");
  });

  it("uses the injected desktop API endpoint and ephemeral token", () => {
    vi.stubGlobal("window", {
      __GEOMINDLITE_RUNTIME__: {
        mode: "desktop",
        apiBaseUrl: "http://127.0.0.1:49123",
        sessionToken: "launch-token",
      },
    });
    expect(getRuntimeMode()).toBe("desktop");
    expect(apiUrl("/api/v1/workspace")).toBe("http://127.0.0.1:49123/api/v1/workspace");
    expect(getSessionToken()).toBe("launch-token");
  });

  it("allows an in-memory token override without browser storage", () => {
    vi.stubGlobal("window", {});
    setSessionToken("temporary");
    expect(getSessionToken()).toBe("temporary");
    setSessionToken(null);
    expect(getSessionToken()).toBeNull();
  });
});
