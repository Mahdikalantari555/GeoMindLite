import { expect, test } from "@playwright/test";

const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=",
  "base64",
);

async function mockGateway(page: import("@playwright/test").Page) {
  let saved = false;
  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    const method = request.method();

    if (path === "/api/health") {
      return route.fulfill({ json: {
        ok: true, version: "0.1.0", workspace: { configured: true },
        search_readiness: "ready",
      }});
    }
    if (path === "/api/v1/rois") return route.fulfill({ json: { rois: [
      { id: "roi-1", name: "Field A", geometry: {
        type: "Polygon", coordinates: [[[48,30],[48.1,30],[48.1,30.1],[48,30.1],[48,30]]],
      }},
    ]}});
    if (path === "/api/v1/data/scenes") return route.fulfill({ json: { scenes: [] }});
    if (path === "/api/v1/agent/conversations") return route.fulfill({ json: { conversations: [] }});
    if (path === "/api/v1/agent/tools") return route.fulfill({ json: { tools: [] }});
    if (path === "/api/v1/layers") return route.fulfill({ json: { layers: [
      { id: "red-1", name: "Red band", kind: "raster", source_path: "red.tif", band: "red", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 64, height: 64, dtype: "uint16", nodata: null, metadata: {}, style: {} },
      { id: "nir-1", name: "NIR band", kind: "raster", source_path: "nir.tif", band: "nir", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 64, height: 64, dtype: "uint16", nodata: null, metadata: {}, style: {} },
      { id: "blue-1", name: "Blue band", kind: "raster", source_path: "blue.tif", band: "blue", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 64, height: 64, dtype: "uint16", nodata: null, metadata: {}, style: {} },
    ]}});
    if (path === "/api/v1/skills" && method === "GET") return route.fulfill({ json: { skills: saved ? [
      { id: "skill-1", name: "Field health check", description: "Compute vegetation index", version: 1, status: "active", created_at: "2026-12-11", updated_at: "2026-12-11" },
    ] : [] }});
    if (path === "/api/v1/skills/draft" && method === "POST") return route.fulfill({ json: {
      model: "mock-draft-model",
      definition: { schema_version: 1, name: "Field health check", description: "Compute vegetation index", steps: [
        { action: "calculate_index", params: { index: "ndvi", red_layer_id: "red-1", nir_layer_id: "nir-1" } },
      ] },
    }});
    if (path === "/api/v1/skills" && method === "POST") {
      const body = request.postDataJSON() as {definition?:{steps?:{params?:Record<string,unknown>}[]}};
      const params = body.definition?.steps?.[0]?.params;
      if (params?.index !== "savi" || params?.soil_factor !== 0.6) {
        return route.fulfill({ status: 422, json: { error: { code: "invalid_skill", message: "visual edits were not serialized" } } });
      }
      saved = true;
      return route.fulfill({ json: {
        id: "skill-1", name: "Field health check", description: "Compute vegetation index",
        version: 1, status: "active", created_at: "2026-12-11", updated_at: "2026-12-11",
      }});
    }
    if (path === "/api/v1/skills/skill-1/run" && method === "POST") return route.fulfill({ json: { job_id: "skill-job", run_id: "run-1" }});
    if (path === "/api/v1/skills/skill-1/runs") return route.fulfill({ json: { runs: [
      { id: "run-1", skill_version: 1, status: "succeeded", inputs: "{}", result: "{}", error_code: null, created_at: "2026-12-11" },
    ]}});
    if (path === "/api/v1/analysis/statistics" && method === "POST") return route.fulfill({ json: { job_id: "analysis-job" }});
    if (path === "/api/v1/analysis/index" && method === "POST") return route.fulfill({ json: { job_id: "analysis-job" }});
    if (path === "/api/v1/analysis/time-series" && method === "POST") return route.fulfill({ json: { job_id: "analysis-job" }});
    if (path === "/api/v1/jobs/analysis-job") return route.fulfill({ json: { id: "analysis-job", status: "succeeded", result: {
      results: [{ layer_id: "red-1", count: 100, min: 0, max: 1, mean: 0.5, std: 0.1, p50: 0.5 }],
      observations: [
        { layer_id: "red-1", date: "2024-06-01", sensor: "landsat", band: "red", value: 0.3, valid_pixels: 1 },
        { layer_id: "nir-1", date: "2024-06-01", sensor: "landsat", band: "nir", value: 0.7, valid_pixels: 1 },
      ],
      missing_observations: 0,
    } }});
    if (path === "/api/v1/jobs/skill-job") return route.fulfill({ json: { id: "skill-job", status: "succeeded", result: { completed: true } }});
    if (path.startsWith("/api/v1/basemap/")) return route.fulfill({ status: 200, contentType: "image/png", body: png });
    return route.fulfill({ status: 404, json: { error: { code: "not_found", message: "mock route not found" } } });
  });
}

test("Analysis tab runs statistics and spectral-index jobs", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Analysis" }).click();
  await expect(page.getByText("Spectral index calculator")).toBeVisible();
  await expect(page.getByRole("button", { name: "Calculate statistics" })).toBeEnabled();
  await expect(page.getByRole("button", { name: "Create NDVI layer" })).toBeEnabled();
  await page.getByRole("button", { name: "Calculate statistics" }).click();
  await expect(page.getByText("Analysis result")).toBeVisible();
  await page.getByRole("button", { name: "Create NDVI layer" }).click();
  await expect(page.getByText("Analysis result")).toBeVisible();
  await page.getByRole("button", { name: "Extract time series" }).click();
  await expect(page.getByRole("img", { name: "Time-series observations by band" })).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export CSV" }).click();
  expect((await download).suggestedFilename()).toBe("geomindlite-time-series.csv");
});

test("Skills tab drafts, validates, saves and runs a workflow", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Skills" }).click();
  await page.getByPlaceholder("Describe the geospatial workflow…").fill("Calculate NDVI for the current field");
  await page.getByRole("button", { name: "Generate draft" }).click();
  await expect(page.getByText("Visual workflow editor")).toBeVisible();
  await page.getByLabel("Index").selectOption("savi");
  await page.getByLabel("Soil factor").fill("0.6");
  await page.getByRole("button", { name: "Validate and save version" }).click();
  await expect(page.getByText("Field health check").first()).toBeVisible();
  await page.getByRole("button", { name: "Run skill" }).click();
  await expect(page.getByText("succeeded")).toBeVisible();
});


test("workspace and agent panels collapse and restore their default layout", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Hide Workspace" }).click();
  await expect(page.getByRole("button", { name: "Show Workspace" })).toBeVisible();
  await page.getByRole("button", { name: "Hide Agent" }).click();
  await expect(page.getByRole("button", { name: "Show Agent" })).toBeVisible();
  await page.getByRole("button", { name: "Reset layout" }).click();
  await expect(page.getByRole("button", { name: "Hide Workspace" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hide Agent" })).toBeVisible();
});
