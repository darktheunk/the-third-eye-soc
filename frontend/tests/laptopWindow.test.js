import {test} from "node:test";
import assert from "node:assert/strict";
import {validWindow, windowCollector} from "../src/laptopWindow.js";

const sample = (time, n = time) => ({time, connections: [{
  id:"private", peer:"192.0.2.1", port:443, location:{lat:1,lon:2},
  received:1000+n, sent:200+n, segs_in:n, segs_out:n,
}]});

test("window exports only measured deltas and excludes identifiers", () => {
  const collect = windowCollector();
  for (let i=0; i<30; i+=3) assert.equal(collect(sample(i)), null);
  const result = collect(sample(30));
  assert.ok(validWindow(result));
  assert.deepEqual(result, {window_id:result.window_id, duration:30, bytes_in:30, bytes_out:30, pkts_in:30, pkts_out:30});
  assert.equal(validWindow({...result,peer:"private"}), false);
  assert.equal(collect(sample(30)), null);
  for (let i=33; i<=60; i+=3) assert.equal(collect(sample(i,30)), null);
});

test("resets and missing counters are excluded and gaps restart sampling", () => {
  const collect = windowCollector();
  collect(sample(0));
  assert.equal(collect(sample(40)), null);
  const missing = sample(50);
  delete missing.connections[0].segs_in;
  collect(missing);
  collect(sample(60));
  assert.equal(collect(sample(70,1)), null);
});
