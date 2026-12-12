import { expect, test } from "@playwright/test";

const enabled = process.env.GEOMINDLITE_E2E_REAL_BACKEND === "1";
test.skip(!enabled, "requires the CI FastAPI workspace and mock LLM services");

test("real FastAPI streams provider text and persists replayable run events", async ({
  page,
  request,
}) => {
  const answer =
    "Real FastAPI provider streaming works end to end, with durable run events replayed after a page refresh.";

  await page.goto("/");
  await page.getByPlaceholder("Ask the agent…").fill("Return the integration test answer.");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(answer, { exact: true })).toBeVisible();

  let run: { run_id: string; status: string } | undefined;
  await expect.poll(async () => {
    const response = await request.get("http://127.0.0.1:8000/api/v1/agent/runs");
    expect(response.ok()).toBeTruthy();
    const payload = await response.json();
    run = payload.runs[0];
    return run?.status;
  }).toBe("completed");

  if (!run) throw new Error("FastAPI did not persist the Agent run.");
  const replay = await request.get(
    `http://127.0.0.1:8000/api/v1/agent/runs/${run.run_id}/events?after=0`,
  );
  expect(replay.ok()).toBeTruthy();
  const events = (await replay.text())
    .split("\n")
    .filter((line) => line.startsWith("data: "))
    .map((line) => JSON.parse(line.slice(6)));
  const types = events.map((event) => event.type);

  expect(types).toContain("text_start");
  expect(types).toContain("text_delta");
  expect(types).toContain("text_end");
  expect(types).toContain("message");
  expect(types).toContain("done");
  expect(
    events.filter((event) => event.type === "text_delta")
      .map((event) => event.delta).join(""),
  ).toBe(answer);
});
