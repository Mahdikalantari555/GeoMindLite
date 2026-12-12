import { expect, test } from "@playwright/test";

const png = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII=",
  "base64",
);

async function mockGateway(
  page: import("@playwright/test").Page,
  options: { activeRun?: boolean; waitForCancel?: boolean; rgbLayers?: boolean; toolError?: boolean } = {},
) {
  let releaseCancellation: () => void = () => undefined;
  const cancellationRequested = new Promise<void>((resolve) => {
    releaseCancellation = resolve;
  });
  let saved = false;
  let validated = false;
  let savedLayerStyle: Record<string, unknown> | null = null;
  const memories: Record<string, unknown>[] = [];
  const proposals: Record<string, unknown>[] = [];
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
      { id: "roi-2", name: "Field B", geometry: {
        type: "Polygon", coordinates: [[[48.2,30],[48.3,30],[48.3,30.1],[48.2,30.1],[48.2,30]]],
      }},
    ]}});
    if (path === "/api/v1/data/scenes") return route.fulfill({ json: { scenes: [] }});
    if (path === "/api/v1/layers" && method === "GET" && options.rgbLayers) return route.fulfill({ json: { layers: [
      { id: "layer-red", name: "Red source", kind: "raster", source_path: "red.tif", scene_row_id: "scene-row-1", band: "red", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 10, height: 10, dtype: "float32", nodata: null, metadata: {}, style: { renderer: "singleband", opacity: 1, palette: "grayscale" }},
      { id: "layer-green", name: "Green source", kind: "raster", source_path: "green.tif", scene_row_id: "scene-row-1", band: "green", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 10, height: 10, dtype: "float32", nodata: null, metadata: {}, style: { renderer: "singleband", opacity: 1, palette: "grayscale" }},
      { id: "layer-blue", name: "Blue source", kind: "raster", source_path: "blue.tif", scene_row_id: "scene-row-1", band: "blue", acquired_at: "2024-06-01", sensor: "landsat", crs: "EPSG:32639", width: 10, height: 10, dtype: "float32", nodata: null, metadata: {}, style: { renderer: "singleband", opacity: 1, palette: "grayscale" }},
    ]}});
    if (path === "/api/v1/layers/layer-red/style" && method === "PATCH") {
      const body = request.postDataJSON() as {style:Record<string,unknown>};
      savedLayerStyle = body.style;
      return route.fulfill({ json: { layer_id: "layer-red", style: body.style }});
    }
    if (path === "/api/v1/data/search" && method === "POST") {
      const body = request.postDataJSON() as {roi_id:string};
      if (body.roi_id !== "roi-2") return route.fulfill({ status: 400, json: { error: { code: "wrong_roi" } } });
      return route.fulfill({ json: { scenes: [
        { scene_id: "LC08_FIELD_B_20240601", date: "2024-06-01", cloud_cover: 12, sensor: "landsat" },
      ]}});
    }
    if (path === "/api/v1/agent/conversations") return route.fulfill({ json: { conversations: [] }});
    if (path === "/api/v1/agent/runs" && method === "GET") return route.fulfill({ json: {
      runs: options.activeRun ? [{
        run_id: "run-restore", conversation_id: "conversation-restore",
        status: "running", error_code: null, last_sequence: 4,
        created_at: 1, updated_at: 2,
      }] : [],
    }});
    if (path === "/api/v1/agent/conversations/conversation-restore") return route.fulfill({ json: {
      id: "conversation-restore", title: "Restore test", created_at: "2026-12-12",
      turns: [{ role: "user", content: "Run the saved analysis.", created_at: "2026-12-12" }],
    }});
    if (path === "/api/v1/agent/runs/run-restore/events") {
      if (options.waitForCancel) await cancellationRequested;
      const events = options.waitForCancel ? [
        { type: "status", stage: "cancelled", run_id: "run-restore", sequence: 5, timestamp: 3 },
        { type: "error", code: "run_cancelled", run_id: "run-restore", sequence: 6, timestamp: 3 },
        { type: "done", conversation_id: "conversation-restore", run_id: "run-restore", sequence: 7, timestamp: 3 },
      ] : [
        { type: "status", stage: "executing", run_id: "run-restore", sequence: 1, timestamp: 1 },
        { type: "tool_call", name: "layer_statistics", arguments: { parameter_names: ["layer_ids"] }, run_id: "run-restore", sequence: 2, timestamp: 1 },
        { type: "tool_result", name: "layer_statistics", result: JSON.stringify({ job_id: "restored-job", status: "running" }), run_id: "run-restore", sequence: 3, timestamp: 2 },
        { type: "text_start", id: "text-restore", run_id: "run-restore", sequence: 4, timestamp: 2 },
        { type: "text_delta", id: "text-restore", delta: "Restored run result.", run_id: "run-restore", sequence: 5, timestamp: 2 },
        { type: "text_end", id: "text-restore", run_id: "run-restore", sequence: 6, timestamp: 2 },
        { type: "message", text: "Restored run result.", run_id: "run-restore", sequence: 7, timestamp: 2 },
        { type: "done", conversation_id: "conversation-restore", run_id: "run-restore", sequence: 8, timestamp: 2 },
      ];
      return route.fulfill({
        headers: { "content-type": "text/event-stream", "cache-control": "no-cache" },
        body: events.map((event) => `data: ${JSON.stringify(event)}\n\n`).join(""),
      });
    }
    if (path === "/api/v1/agent/runs/run-restore/cancel" && method === "POST") {
      releaseCancellation();
      return route.fulfill({ json: { run_id: "run-restore", status: "cancelled", error_code: "run_cancelled" }});
    }
    if (path === "/api/v1/agent/tools") return route.fulfill({ json: { tools: [] }});
    if (path === "/api/v1/agent/memories" && method === "GET") return route.fulfill({ json: { memories }});
    if (path === "/api/v1/agent/memories/memory-1" && method === "PATCH") {
      Object.assign(memories[0] ?? {}, request.postDataJSON(), { updated_at: 2 });
      return route.fulfill({ json: memories[0] });
    }
    if (path === "/api/v1/agent/memories/memory-1" && method === "DELETE") {
      memories.splice(0, 1);
      return route.fulfill({ json: { deleted: "memory-1" }});
    }
    if (path === "/api/v1/agent/memory-proposals" && method === "GET") {
      const status = url.searchParams.get("status");
      return route.fulfill({ json: { proposals: status ? proposals.filter((proposal) => proposal.status === status) : proposals }});
    }
    if (path === "/api/v1/agent/memory-proposals" && method === "POST") {
      const body = request.postDataJSON() as {content:string;category:string;rationale?:string};
      const proposal = { id: "proposal-1", ...body, status: "pending", source_run_id: null, source_conversation_id: null, created_at: 1, resolved_at: null };
      proposals.push(proposal);
      return route.fulfill({ status: 201, json: proposal });
    }
    if (path === "/api/v1/agent/memory-proposals/proposal-1/approve" && method === "POST") {
      const memory = { id: "memory-1", category: proposals[0]?.category, content: proposals[0]?.content, status: "active", source_run_id: null, source_conversation_id: null, created_at: 1, updated_at: 1 };
      memories.push(memory);
      proposals[0].status = "approved";
      return route.fulfill({ json: memory });
    }
    if (path === "/api/v1/agent/memory-proposals/proposal-1/reject" && method === "POST") {
      proposals[0].status = "rejected";
      return route.fulfill({ json: { proposal_id: "proposal-1", status: "rejected" }});
    }
    if (path === "/api/v1/agent/ui-chat" && method === "POST") {
      const chunks = [
        { type: "start", messageId: "run-1" },
        { type: "start-step" },
        { type: "data-run", data: { run_id: "run-1" } },
        { type: "data-agent-status", data: { stage: "executing", sequence: 1, timestamp: 1 } },
        { type: "data-tool-call", data: { name: "layer_statistics", arguments: { layer_ids: ["red-1"] }, sequence: 2, timestamp: 1 } },
        { type: "data-approval-required", data: { approval_id: "approval-1", tool_name: "scene_download", summary: "{\\\"scene_id\\\":\\\"scene-1\\\",\\\"sensor\\\":\\\"landsat\\\"}", sequence: 3, timestamp: 1 } },
        { type: "data-tool-result", data: { name: "layer_statistics", result: options.toolError ? JSON.stringify({ error: "layer_not_found", message: "Layer not found." }) : JSON.stringify({ job_id: "job-1", status: "running" }), sequence: 3, timestamp: 1 } },
        { type: "text-start", id: "text-1" },
        { type: "text-delta", id: "text-1", delta: "The raster analysis completed." },
        { type: "text-end", id: "text-1" },
        { type: "finish", finishReason: "stop" },
      ];
      return route.fulfill({
        status: 200,
        headers: { "content-type": "text/event-stream", "x-vercel-ai-ui-message-stream": "v1", "cache-control": "no-cache" },
        body: chunks.map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`).join("") + "data: [DONE]\n\n",
      });
    }
    if (path === "/api/v1/jobs/job-1") return route.fulfill({ json: {
      job_id: "job-1", kind: "layer-statistics", status: "succeeded", progress: 1,
      stage: "complete", error_code: null, correlation_id: "cid", created_at: 1, updated_at: 2,
    }});
    if (path === "/api/v1/agent/approvals/approval-1/approve" && method === "POST") {
      return route.fulfill({ json: {
        id: "approval-1", run_id: "run-1", tool_name: "scene_download",
        summary: "{\\\"scene_id\\\":\\\"scene-1\\\",\\\"sensor\\\":\\\"landsat\\\"}",
        status: "approved", created_at: 1, resolved_at: 2,
      }});
    }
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
    if (path === "/api/v1/skills/validate" && method === "POST") {
      const body = request.postDataJSON() as {definition:unknown};
      validated = true;
      return route.fulfill({ json: { valid: true, definition: body.definition }});
    }
    if (path === "/api/v1/skills" && method === "POST") {
      if (!validated) return route.fulfill({ status: 409, json: { error: { code: "skill_not_validated" } } });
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
  return { getSavedLayerStyle: () => savedLayerStyle };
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
  await page.locator('select[aria-label="Index"]').selectOption("savi");
  await page.getByLabel("Soil factor").fill("0.6");
  await page.getByRole("button", { name: "Validate draft" }).click();
  await expect(page.getByText("Draft validated. Approve it to save an executable version.")).toBeVisible();
  await page.getByRole("button", { name: "Approve and save version" }).click();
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
  await page.reload();
  await expect(page.getByRole("button", { name: "Show Workspace" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Show Agent" })).toBeVisible();
  await page.getByRole("button", { name: "Reset layout" }).click();
  await expect(page.getByRole("button", { name: "Hide Workspace" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hide Agent" })).toBeVisible();
});


test("Teach Agent requires approval before activating Memory", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Teach" }).click();
  await page.getByPlaceholder("e.g. Prefer Sentinel-2 imagery when cloud cover is below 20%.").fill("Prefer field-relative phenology stages.");
  await page.getByPlaceholder("preference").fill("workflow");
  await page.getByRole("button", { name: "Create proposal" }).click();
  await expect(page.getByText("Pending approval")).toBeVisible();
  await expect(page.getByText("Prefer field-relative phenology stages.").first()).toBeVisible();
  await page.getByRole("button", { name: "Approve Memory" }).click();
  await expect(page.getByText("Approved Memory", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.locator("textarea").last().fill("Prefer phenology-stage normalized comparisons.");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByText("Prefer phenology-stage normalized comparisons.")).toBeVisible();
});

test("Agent timeline displays durable child-job progress and elapsed time", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByPlaceholder("Ask the agent…").fill("Calculate raster statistics.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("The raster analysis completed.")).toBeVisible();
  await expect(page.getByText("Approve operation · scene_download")).toBeVisible();
  await page.getByRole("button", { name: "Approve" }).click();
  await expect(page.getByText("approved", { exact: true })).toBeVisible();
  await page.getByText(/Activity timeline/).click();
  await expect(page.getByText("100% · complete")).toBeVisible();
});


test("Acquisition search uses the explicitly selected AOI", async ({ page }) => {
  await mockGateway(page);
  await page.goto("/");
  await page.getByRole("button", { name: "Data" }).click();
  await expect(page.getByRole("option", { name: "Field B" })).toBeAttached();
  await page.getByLabel("Selected AOI").selectOption("roi-2");
  await expect(page.getByText("Effective query")).toBeVisible();
  await expect(page.getByText("AOI: Field B")).toBeVisible();
  await expect(page.getByText("Sensor: landsat")).toBeVisible();
  await page.getByRole("button", { name: "Search" }).click();
  await expect(page.getByText("LC08_FIELD_B_20240601")).toBeVisible();
});


test("Agent restores persisted timeline events after a page refresh", async ({ page }) => {
  await mockGateway(page, { activeRun: true });
  await page.goto("/");
  await expect(page.getByText("Restored run result.", { exact: true })).toHaveCount(1);
  await page.reload();
  await expect(page.getByText("Restored run result.", { exact: true })).toHaveCount(1);
  await page.getByText(/Activity timeline/).click();
  await expect(page.getByText("layer_statistics", { exact: true })).toBeVisible();
});

test("Stop cancels a restored active Agent run through the backend", async ({ page }) => {
  await mockGateway(page, { activeRun: true, waitForCancel: true });
  await page.goto("/");
  await expect(page.getByRole("button", { name: "Stop" })).toBeEnabled();
  await page.getByRole("button", { name: "Stop" }).click();
  await expect(page.getByText("Cancelled…", { exact: true })).toBeVisible();
});


test("Layer Manager exposes validated RGB band assignment", async ({ page }) => {
  const mock = await mockGateway(page, { rgbLayers: true });
  await page.goto("/");
  await page.getByRole("button", { name: "Layers" }).click();
  await expect(page.getByText("Layer Manager")).toBeVisible();
  await page.getByLabel("Renderer Red source").selectOption("rgb");
  await page.getByLabel("Red band Red source").selectOption("red");
  await page.getByLabel("Green band Red source").selectOption("green");
  await page.getByLabel("Blue band Red source").selectOption("blue");
  await page.getByRole("button", { name: "Save style" }).first().click();
  await expect.poll(() => mock.getSavedLayerStyle()).toMatchObject({
    renderer: "rgb",
    rgb_bands: ["red", "green", "blue"],
  });
});


test("Agent timeline marks tool-level errors as failed", async ({ page }) => {
  await mockGateway(page, { toolError: true });
  await page.goto("/");
  await page.getByPlaceholder("Ask the agent…").fill("Inspect a missing raster layer.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText("The raster analysis completed.")).toBeVisible();
  await page.getByText(/Activity timeline/).click();
  await expect(page.locator('li[data-activity-status="failed"]')).toBeVisible();
  await expect(page.getByText(/layer_not_found/)).toBeVisible();
});
