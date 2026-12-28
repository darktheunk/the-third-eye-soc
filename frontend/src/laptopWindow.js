const keys = ["received", "sent", "segs_in", "segs_out"];

export function windowCollector() {
  let previous, start;
  let totals = [0, 0, 0, 0];
  return sample => {
    const old = previous;
    previous = sample;
    if (!old || sample.time <= old.time || sample.time - old.time > 12 || sample.time - start > 60) {
      start = sample.time;
      totals = [0, 0, 0, 0];
      return null;
    }
    const baseline = new Map(old.connections.map(row => [row.id, row]));
    for (const row of sample.connections) {
      const prior = baseline.get(row.id);
      if (!prior || row.peer !== prior.peer || row.port !== prior.port) continue;
      const changes = keys.map(key => row[key] - prior[key]);
      if (changes.some(value => !Number.isSafeInteger(value) || value < 0)) continue;
      changes.forEach((value, index) => { totals[index] += value; });
    }
    const duration = sample.time - start;
    if (duration < 30) return null;
    const [bytes_in, bytes_out, pkts_in, pkts_out] = totals;
    start = sample.time;
    totals = [0, 0, 0, 0];
    if (!pkts_in && !pkts_out) return null;
    return { window_id: crypto.randomUUID().replaceAll("-", ""), duration, bytes_in, bytes_out, pkts_in, pkts_out };
  };
}

export function validWindow(data) {
  const counters = ["bytes_in", "bytes_out", "pkts_in", "pkts_out"];
  return data && Object.keys(data).length === 6 && typeof data.window_id === "string"
    && /^[a-f0-9]{32}$/.test(data.window_id) && Number.isFinite(data.duration)
    && data.duration >= 30 && data.duration <= 60
    && counters.every(k => Number.isSafeInteger(data[k]) && data[k] >= 0)
    && data.pkts_in + data.pkts_out > 0;
}
