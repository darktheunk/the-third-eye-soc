import test from "node:test";
import assert from "node:assert/strict";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";
import { toFeedItem } from "../src/hooks/summarize.js";

test("map renders samples and reported routes even if the newest alert is unlocated", async () => {
  const vite = await createServer({
    envDir: false, server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { WorldMapWidget } = await vite.ssrLoadModule("/src/components/dashboard/WorldMapWidget.jsx");
    const render = alerts => renderToStaticMarkup(React.createElement(WorldMapWidget, { alerts }));
    const samples = ["DDOS_SYN_FLOOD", "C2_BEACONING", "DGA_DNS", "DATA_EXFILTRATION", "PORT_SCAN"]
      .map((attack_type, i) => toFeedItem({ alert_id: `alert_2026_00${i + 1}`, attack_type,
        source_ip: `192.0.2.${i + 1}`, target_ip: "10.0.0.1", status: "NEW", evidence: {} }));
    const sampleMap = render(samples);
    assert.equal(sampleMap.match(/attack-arc-anim/g)?.length, 5);
    assert.equal(sampleMap.match(/<animateMotion/g)?.length, 10);
    assert.match(sampleMap, /5 simulated/);
    const unknown = toFeedItem({ alert_id: "unknown", source_ip: "10.0.0.2", status: "NEW" });
    const mapped = toFeedItem({ alert_id: "reported", source_ip: "10.0.0.3", status: "NEW",
      evidence: { source_lat: 10, source_lon: 12, target_lat: 30, target_lon: 40 } });
    const mixed = render([unknown, mapped]);
    assert.match(mixed, /attack-trajectories/);
    assert.doesNotMatch(mixed, /simulated|NaN/);
    assert.match(render([unknown]), /Source IP/);
  } finally {
    await vite.close();
  }
});
