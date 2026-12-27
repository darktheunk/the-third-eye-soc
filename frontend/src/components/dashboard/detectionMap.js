function number(value) {
  if (typeof value === "string" && value.trim()) return Number(value);
  return typeof value === "number" ? value : NaN;
}

export function coordinates(evidence, side) {
  for (const name of [side, side === "source" ? "src" : "dst"]) {
    const point = evidence?.[name + "_geo"];
    const lat = number(point?.lat ?? point?.latitude ?? evidence?.[name + "_lat"]);
    const lon = number(point?.lon ?? point?.lng ?? point?.longitude ?? evidence?.[name + "_lon"]);
    if (Math.abs(lat) <= 90 && Math.abs(lon) <= 180) return [lon, lat];
  }
  return null;
}

export function detectionsForMap(alerts) {
  return alerts.filter(item => item.attackType?.toUpperCase() !== "BENIGN" && item.status !== "FALSE_POSITIVE");
}

// Illustrative locations only for the five fixtures in data/supabase_seed.sql.
// Never infer geography from a private address or use these as live evidence.
const demoRoutes = new Map([
  ["alert_2026_001", ["DDOS_SYN_FLOOD", [-74, 40.7], [72.9, 19.1]]],
  ["alert_2026_002", ["C2_BEACONING", [103.8, 1.3], [8.7, 50.1]]],
  ["alert_2026_003", ["DGA_DNS", [151.2, -33.9], [139.7, 35.7]]],
  ["alert_2026_004", ["DATA_EXFILTRATION", [-46.6, -23.6], [8.7, 50.1]]],
  ["alert_2026_005", ["PORT_SCAN", [2.4, 48.9], [72.9, 19.1]]],
]);

export function mapEndpoints(item) {
  const evidence = item.raw?.evidence;
  const origin = coordinates(evidence, "source");
  const target = coordinates(evidence, "target");
  const sample = demoRoutes.get(item.id);
  if (!origin && !target && sample && item.attackType === sample[0]) {
    return { origin: sample[1], target: sample[2], simulated: true };
  }
  return { origin, target, simulated: false };
}
