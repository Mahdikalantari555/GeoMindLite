import { createServer } from "node:http";

const answer = [
  "Real FastAPI provider streaming ",
  "works end to end, with durable run events ",
  "replayed after a page refresh.",
];

const server = createServer((request, response) => {
  if (request.method === "GET" && request.url === "/healthz") {
    response.writeHead(200, { "content-type": "text/plain" });
    response.end("ok");
    return;
  }
  if (request.method !== "POST" || request.url !== "/v1/chat/completions") {
    response.writeHead(404);
    response.end();
    return;
  }

  let body = "";
  request.setEncoding("utf8");
  request.on("data", (chunk) => { body += chunk; });
  request.on("end", () => {
    let payload;
    try {
      payload = JSON.parse(body);
    } catch {
      response.writeHead(400);
      response.end("invalid JSON");
      return;
    }
    if (!payload.stream) {
      response.writeHead(400, { "content-type": "application/json" });
      response.end(JSON.stringify({ error: { message: "stream is required" } }));
      return;
    }

    response.writeHead(200, {
      "content-type": "text/event-stream",
      "cache-control": "no-cache",
      connection: "keep-alive",
    });
    for (const content of answer) {
      response.write(`data: ${JSON.stringify({
        choices: [{ index: 0, delta: { content }, finish_reason: null }],
      })}\n\n`);
    }
    response.write(`data: ${JSON.stringify({
      choices: [{ index: 0, delta: {}, finish_reason: "stop" }],
    })}\n\n`);
    response.write("data: [DONE]\n\n");
    response.end();
  });
});

const port = Number(process.env.GEOMINDLITE_E2E_LLM_PORT ?? 8001);
server.listen(port, "127.0.0.1");
