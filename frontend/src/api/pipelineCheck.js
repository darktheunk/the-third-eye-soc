// Match the benign control used in the Redis intake integration test.
export function makeControlFlow() {
  const octet = () => 1 + Math.floor(Math.random() * 254);
  return {
    flow_id: "soc-check-" + crypto.randomUUID(),
    src_ip: "192.0.2." + octet(), dst_ip: "198.51.100." + octet(),
    src_port: 80, dst_port: 443, protocol: "TCP",
    duration: 20, pkts_in: 120, bytes_in: 84000,
    extra_metadata: { synthetic: true },
  };
}

export async function checkPipeline(flow, backend, supabase, progress, signal) {
  const response = await backend("/flows", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify(flow), signal,
  });
  if (response.status === 200) throw new Error("Direct SQL intake accepted the flow. Check REDIS_FLOW_ENABLED.");
  if (response.status === 503) throw new Error("Backend unavailable. Check Redis connectivity and backend logs.");
  if (response.status === 401 || response.status === 403) throw new Error("Sign in again with an operator or admin account.");
  if (response.status !== 202) throw new Error("Submission returned HTTP " + response.status);
  const receipt = await response.json();
  if (receipt.flow_id !== flow.flow_id || !receipt.event_id) throw new Error("Unexpected queue receipt.");
  progress("Queued in Redis. Waiting for the worker to save the flow…");
  let stored;
  while (!signal.aborted) {
    if (!stored) {
      const result = await backend("/flows/" + flow.flow_id, { signal });
      if (result.ok) {
        stored = await result.json();
        if (stored.flow_id !== flow.flow_id || !stored.timestamp) throw new Error("Unexpected stored flow.");
        progress("Flow saved. Checking the Supabase dashboard record…");
      } else if (result.status !== 404) throw new Error("Flow lookup returned HTTP " + result.status);
    }
    if (stored) {
      const params = new URLSearchParams({
        select: "bot_scores,status,attack_type", limit: 1, order: "created_at.asc",
        source_ip: "eq." + flow.src_ip, target_ip: "eq." + flow.dst_ip,
        created_at: "gte." + stored.timestamp,
      });
      const [alert] = await supabase("/rest/v1/threat_alerts?" + params, { signal });
      if (alert) {
        const count = Object.keys(alert.bot_scores ?? {}).length;
        if (!count) throw new Error("Dashboard record found without bot scores.");
        return "Redis → SQL → dashboard verified. " + count + " bot scores · " + alert.attack_type + " · " + alert.status;
      }
    }
    await new Promise(resolve => setTimeout(resolve, 3000));
  }
  signal.throwIfAborted();
}
