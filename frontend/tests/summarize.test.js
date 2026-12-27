import test from "node:test";
import assert from "node:assert/strict";
import { summarize } from "../src/hooks/summarize.js";

const now = new Date("2026-10-05T12:10:00Z");
const alert = (id, status, severity, hours = 0) => ({
  alert_id: id, status, severity, created_at: new Date(now - hours * 3600000).toISOString(),
  source_ip: "192.0.2.1", target_ip: "192.0.2.2", target_port: 443, attack_type: "type-" + id,
});

test("open, critical and resolved counts use status and severity independently", () => {
  const data = summarize([
    alert(1, "NEW", "CRITICAL"), alert(2, "INVESTIGATING", "MEDIUM"),
    alert(3, "FALSE_POSITIVE", "CRITICAL"), alert(4, "RESOLVED", "HIGH"),
    alert(5, "RESOLVED", "LOW", 26),
  ], [{status:"HEALTHY"}, {status:"OFFLINE"}], now);
  assert.deepEqual(data.stats.map(stat => stat.value), [5, 2, 1, 2, 1]);
  assert.deepEqual(data.open.map(item => item.id), [1, 2]);
  assert.equal(data.feed[0].destination, "192.0.2.2:443");
  assert.equal(data.trend.at(-1).active, 2);
  assert.equal(data.trend.at(-1).critical, 1);
  assert.equal(data.trend.at(-1).resolved, 1);
  assert.equal(data.trend.reduce((sum, point) => sum + point.threats, 0), 4);
});

test("missing bot data stays unknown and empty alerts stay zero", () => {
  for (const bots of [null, []]) {
    const data = summarize([], bots, now);
    assert.deepEqual(data.stats.map(stat => stat.value), [0, 0, 0, 0, null]);
    assert.equal(data.distribution.length, 0);
  }
});

test("all categories contribute to the chart even beyond six", () => {
  const rows = Array.from({length: 8}, (_, i) => alert(i, "NEW", "LOW"));
  const data = summarize(rows, null, now);
  assert.equal(data.distribution.reduce((sum, item) => sum + item.value, 0), rows.length);
});
