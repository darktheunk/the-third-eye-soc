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

test("extended window measures activity without exporting socket or system data", () => {
  const collect = windowCollector({extended:true});
  let result;
  for (const t of [0, 10, 20, 30]) {
    const s = sample(t, t < 20 ? 0 : 30);
    s.system = {AttemptFails:12345};
    if (t >= 10) s.connections.push({...s.connections[0], id:"second"});
    if (t === 20) s.total = 101;
    result = collect(s);
  }
  assert.deepEqual(result.summary, {
    sockets_seen:2, unique_peers:1, new_sockets:1, mean_observed_seconds:25,
    peak_segments_per_second:12, segment_rate_stddev:5.657, samples:4, truncated:true,
  });
  assert.equal(validWindow(result),true);
  assert.equal(validWindow({...result,summary:{...result.summary,peer:"private"}}),false);
  assert.equal(validWindow({...result,summary:{...result.summary,unique_peers:4}}),false);
  assert.equal(validWindow({...result,summary:{...result.summary,segment_rate_stddev:Infinity}}),false);
  assert.doesNotMatch(JSON.stringify(result), /private|192\.0|AttemptFails|"second"/);
});

test("extended counters restart on long gaps", () => {
  const collect = windowCollector({extended:true});
  collect(sample(0));
  collect(sample(3));
  collect(sample(60));
  collect(sample(70));
  collect(sample(80));
  const result = collect(sample(90));
  assert.equal(result.summary.samples,4);
  assert.equal(result.summary.mean_observed_seconds,30);
  assert.equal(result.summary.segment_rate_stddev,0);
});

test("local recordings keep measured idle windows without changing cloud behavior", () => {
  const local = windowCollector({extended:true, includeIdle:true});
  const cloud = windowCollector({extended:true});
  const missing = windowCollector({extended:true, includeIdle:true});
  let result;
  for (let time=0; time<=30; time+=3) {
    result = local(sample(time,0));
    assert.equal(cloud(sample(time,0)),null);
    const incomplete = sample(time,0);
    if (time === 12) delete incomplete.connections[0].segs_in;
    assert.equal(missing(incomplete),null);
  }
  assert.equal(result.summary.samples,11);
  assert.equal(result.pkts_in + result.pkts_out,0);
  assert.equal(validWindow(result),false);
});
