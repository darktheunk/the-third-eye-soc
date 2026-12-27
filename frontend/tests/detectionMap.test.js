import test from "node:test";
import assert from "node:assert/strict";
import { coordinates, detectionsForMap, mapEndpoints } from "../src/components/dashboard/detectionMap.js";

test("unlocated detections remain available for network paths", () => {
  const alert = { attackType: "DDOS", status: "NEW", source: "198.51.100.4", destination: "10.0.0.5" };
  assert.deepEqual(detectionsForMap([alert, {attackType:"BENIGN"}, {status:"FALSE_POSITIVE"}]), [alert]);
});

test("coordinates use longitude first and accept zero, aliases and numeric strings", () => {
  assert.deepEqual(coordinates({src_geo: {latitude:"0", longitude:"72.8"}}, "source"), [72.8, 0]);
  assert.deepEqual(coordinates({target_lat:10, target_lon:0}, "target"), [0, 10]);
  assert.equal(coordinates({source_lat:"", source_lon:0}, "source"), null);
  assert.equal(coordinates({source_lat:100, source_lon:0}, "source"), null);
});

test("demo coordinates stay limited to matching seeded alerts", () => {
  const demo = { id: "alert_2026_001", attackType: "DDOS_SYN_FLOOD" };
  assert.equal(mapEndpoints(demo).simulated, true);
  assert.equal(mapEndpoints({ ...demo, id: "live" }).origin, null);
  assert.equal(mapEndpoints({ ...demo, attackType: "OTHER" }).origin, null);
  const raw = { evidence: { src_lat: 0, src_lon: 42 } };
  assert.deepEqual(mapEndpoints({ ...demo, raw }), {
    origin: [42, 0], target: null, simulated: false,
  });
});
