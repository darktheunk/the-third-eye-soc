import test from "node:test";
import assert from "node:assert/strict";
import { checkPipeline, makeControlFlow } from "../src/api/pipelineCheck.js";

test("one synthetic submission requires a stored flow and dashboard scores", async () => {
  const flow = makeControlFlow();
  assert.match(flow.src_ip, /^192\.0\.2\./);
  assert.match(flow.dst_ip, /^198\.51\.100\./);
  const calls = [];
  const backend = async (path, options) => {
    calls.push(path);
    if (options.method === "POST") {
      assert.deepEqual(JSON.parse(options.body), flow);
      return Response.json({ flow_id: flow.flow_id, event_id: "1-0" }, {status: 202});
    }
    return Response.json({...flow, timestamp: "2026-01-01T00:00:00Z"});
  };
  const dashboard = async path => {
    const query = new URL(path, "https://example.org").searchParams;
    assert.equal(query.get("source_ip"), "eq." + flow.src_ip);
    assert.equal(query.get("target_ip"), "eq." + flow.dst_ip);
    assert.equal(query.get("created_at"), "gte.2026-01-01T00:00:00Z");
    return [{bot_scores: {ddos_bot: 1, scanning_bot: 1}, status: "RESOLVED", attack_type: "BENIGN"}];
  };
  const result = await checkPipeline(flow, backend, dashboard, () => {}, new AbortController().signal);
  assert.match(result, /2 bot scores · BENIGN · RESOLVED/);
  assert.deepEqual(calls, ["/flows", "/flows/" + flow.flow_id]);
});

test("direct SQL, invalid receipts and missing bot results never pass", async () => {
  const flow = makeControlFlow();
  const run = backend => checkPipeline(flow, backend, async () => [{}], () => {}, new AbortController().signal);
  await assert.rejects(run(async () => Response.json({})), /Direct SQL/);
  await assert.rejects(run(async () => Response.json({}, {status: 202})), /receipt/);
  await assert.rejects(run(async (_, options) => options.method
    ? Response.json({flow_id: flow.flow_id, event_id: "1-0"}, {status: 202})
    : Response.json({...flow, timestamp: "2026-01-01T00:00:00Z"})), /without bot scores/);
});
