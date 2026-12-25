import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const alerts = JSON.parse(readFileSync(0, "utf8"));
const vite = await createServer({
  envDir: false,
  server: { middlewareMode: true, hmr: false, watch: null },
  optimizeDeps: { noDiscovery: true },
});
try {
  const { toFeedItem } = await vite.ssrLoadModule("/src/hooks/useSocData.js");
  const { ThreatFeed } = await vite.ssrLoadModule("/src/components/dashboard/ThreatFeed.jsx");
  const items = alerts.map(toFeedItem);
  const markup = renderToStaticMarkup(React.createElement(ThreatFeed, { items, isLoading: false }));
  for (const item of items) {
    assert.ok(markup.includes(item.title));
    assert.ok(markup.includes(item.severity));
  }
  console.log("Rendered dashboard feed:", items.map(({ title, severity }) => ({ title, severity })));
} finally {
  await vite.close();
}
