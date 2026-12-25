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
