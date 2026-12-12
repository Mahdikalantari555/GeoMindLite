import { afterEach, describe, expect, it, vi } from "vitest";
import { apiUrl, getRuntimeMode, getSessionToken, resetSessionToken, setSessionToken } from "./runtime";
import { api } from "./api";
import { mapRequest, pickWorkspaceFolder } from "./runtime";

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

  it("routes MapLibre tile templates through the active runtime API origin", () => {
    vi.stubGlobal("window", {
      __GEOMINDLITE_RUNTIME__: {
        mode: "desktop",
        apiBaseUrl: "http://127.0.0.1:49123",
        sessionToken: "launch-token",
      },
    });
    expect(api.basemapTileUrl()).toBe("http://127.0.0.1:49123/api/v1/basemap/{z}/{x}/{y}.png");
    expect(api.sceneTileUrl("scene / 1", "red,green,blue")).toBe(
      "http://127.0.0.1:49123/api/v1/data/tiles/scene%20%2F%201/{z}/{x}/{y}.png?bands=red%2Cgreen%2Cblue",
    );
  });

  it("adds the launch token only to API tile requests", () => {
    vi.stubGlobal("window", {
      __GEOMINDLITE_RUNTIME__: {
        mode: "desktop",
        apiBaseUrl: "http://127.0.0.1:49123",
        sessionToken: "secret-launch-token",
      },
    });
    expect(mapRequest("http://127.0.0.1:49123/api/v1/basemap/1/2/3.png")).toEqual({
      url: "http://127.0.0.1:49123/api/v1/basemap/1/2/3.png",
      headers: { Authorization: "Bearer secret-launch-token" },
    });
    expect(mapRequest("https://tiles.example.org/1/2/3.png")).toEqual({
      url: "https://tiles.example.org/1/2/3.png",
    });
    expect(mapRequest("https://tiles.example.org/api/tiles/1/2/3.png")).toEqual({
      url: "https://tiles.example.org/api/tiles/1/2/3.png",
    });
  });

  it("allows an in-memory token override without browser storage", () => {
    vi.stubGlobal("window", {});
    setSessionToken("temporary");
    expect(getSessionToken()).toBe("temporary");
    setSessionToken(null);
    expect(getSessionToken()).toBeNull();
  });
});

describe("desktop native capabilities", () => {
  it("requests a workspace directory through the narrow Tauri command", async () => {
    const invoke = vi.fn().mockResolvedValue("/home/user/GeoMindLite");
    vi.stubGlobal("window", {
      __GEOMINDLITE_RUNTIME__: { mode: "desktop" },
      __TAURI__: { core: { invoke } },
    });
    await expect(pickWorkspaceFolder()).resolves.toBe("/home/user/GeoMindLite");
    expect(invoke).toHaveBeenCalledWith("pick_workspace_folder");
  });

  it("does not invoke native APIs in browser mode", async () => {
    vi.stubGlobal("window", {});
    await expect(pickWorkspaceFolder()).resolves.toBeNull();
  });
});
