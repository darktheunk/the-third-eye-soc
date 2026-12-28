// Explicit, finite local sample. stdout contains only validated aggregate windows.
import { windowCollector, validWindow } from "../frontend/src/laptopWindow.js";
import { setTimeout as delay } from "node:timers/promises";

const count = Number(process.argv[2] ?? 1);
if (!Number.isInteger(count) || count < 1 || count > 120) throw Error("Expected 1–120 windows");
const collect = windowCollector({extended: true});
let saved = 0;
const deadline = Date.now() + (count + 1) * 60000;
while (saved < count && Date.now() < deadline) {
  const response = await fetch("http://127.0.0.1:8765/connections", {
    headers: {"X-Local-Map":"1", "Sec-Fetch-Site":"same-origin"},
    redirect:"error", signal:AbortSignal.timeout(8000),
  });
  if (!response.ok) throw Error("Collector unavailable: " + response.status);
  const record = collect(await response.json());
  if (record) {
    if (!validWindow(record)) throw Error("Invalid window");
    console.log(JSON.stringify(record));
    saved++;
  }
  if (saved < count) await delay(3050);
}
if (saved < count) throw Error("Too few active windows before timeout");
