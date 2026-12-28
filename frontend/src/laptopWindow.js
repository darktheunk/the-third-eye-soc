const keys = ["received", "sent", "segs_in", "segs_out"];
const counts = ["sockets_seen", "new_sockets", "unique_peers", "samples"];
const measurements = ["mean_observed_seconds", "peak_segments_per_second", "segment_rate_stddev"];
const rounded = n => Math.round(n * 1000) / 1000;

function observation(sample) {
  return {
    sockets: new Set(sample.connections.map(row => row.id)),
    peers: new Set(sample.connections.map(row => row.peer)),
    initial: sample.connections.length,
    truncated: sample.total > sample.connections.length,
    rates: [], seconds: 0,
  };
}

function summarize(state, packets, duration) {
  const average = packets / duration;
  const variance = state.rates.reduce((sum, {rate, elapsed}) =>
    sum + elapsed * (rate - average) ** 2, 0) / duration;
  return {
    sockets_seen: state.sockets.size,
    new_sockets: state.sockets.size - state.initial,
    unique_peers: state.peers.size,
    mean_observed_seconds: rounded(state.seconds / state.sockets.size),
    peak_segments_per_second: rounded(Math.max(...state.rates.map(item => item.rate))),
    segment_rate_stddev: rounded(Math.sqrt(variance)),
    samples: state.rates.length + 1,
    truncated: state.truncated,
  };
}

export function windowCollector({extended = false, includeIdle = false} = {}) {
  let previous, start, state, totals;
  function reset(sample) {
    start = sample.time;
    totals = [0, 0, 0, 0];
    state = extended ? observation(sample) : null;
  }
  return sample => {
    const old = previous;
    previous = sample;
    if (!old || sample.time <= old.time || sample.time - old.time > 12 || sample.time - start > 60) {
      reset(sample);
      return null;
    }
    const elapsed = sample.time - old.time;
    const baseline = new Map(old.connections.map(row => [row.id, row]));
    let segments = 0;
    let measured = false;
    for (const row of sample.connections) {
      state?.sockets.add(row.id);
      state?.peers.add(row.peer);
      const prior = baseline.get(row.id);
      if (!prior || row.peer !== prior.peer || row.port !== prior.port) continue;
      if (state) state.seconds += elapsed;
      if (keys.some(key => !Number.isSafeInteger(row[key]) || !Number.isSafeInteger(prior[key]))) continue;
      const changes = keys.map(key => row[key] - prior[key]);
      if (changes.some(value => value < 0)) continue;
      measured = true;
      changes.forEach((value, index) => { totals[index] += value; });
      segments += changes[2] + changes[3];
    }
    if (state) {
      state.truncated ||= sample.total > sample.connections.length;
      state.rates.push({rate: segments / elapsed, elapsed, measured});
    }
    const duration = sample.time - start;
    if (duration < 30) return null;
    const [bytes_in, bytes_out, pkts_in, pkts_out] = totals;
    const usable = pkts_in + pkts_out > 0 ||
      (includeIdle && state && state.rates.every(item => item.measured));
    const summary = state && usable ? summarize(state, pkts_in + pkts_out, duration) : null;
    reset(sample);
    if (!usable) return null;
    const window = { window_id: crypto.randomUUID().replaceAll("-", ""), duration, bytes_in, bytes_out, pkts_in, pkts_out };
    if (summary) window.summary = summary;
    return window;
  };
}

function validSummary(s) {
  return s && Object.keys(s).length === 8 && typeof s.truncated === "boolean"
    && counts.every(k => Number.isSafeInteger(s[k]) && s[k] >= 0)
    && measurements.every(k => Number.isFinite(s[k]) && s[k] >= 0)
    && s.samples >= 2 && s.samples <= 61 && s.sockets_seen <= 6100
    && s.unique_peers >= 1 && s.unique_peers <= s.sockets_seen
    && s.new_sockets <= s.sockets_seen && s.mean_observed_seconds <= 60;
}

export function validWindow(data) {
  const counters = ["bytes_in", "bytes_out", "pkts_in", "pkts_out"];
  if (!data || typeof data !== "object") return false;
  const extended = Object.hasOwn(data, "summary");
  return Object.keys(data).length === (extended ? 7 : 6) && (!extended || validSummary(data.summary))
    && typeof data.window_id === "string" && /^[a-f0-9]{32}$/.test(data.window_id)
    && Number.isFinite(data.duration) && data.duration >= 30 && data.duration <= 60
    && counters.every(k => Number.isSafeInteger(data[k]) && data[k] >= 0)
    && data.pkts_in + data.pkts_out > 0;
}
