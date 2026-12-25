import test from "node:test";
import assert from "node:assert/strict";
import { coordinates, detectionsForMap } from "../src/components/dashboard/detectionMap.js";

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
