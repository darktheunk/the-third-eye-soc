import { useEffect, useRef, useState } from "react";
import { backendFetch } from "../../api/backend";
import { supabaseRequest } from "../../api/supabase";
import { checkPipeline, makeControlFlow } from "../../api/pipelineCheck";

export function PipelineCheck() {
  const active = useRef(null);
  const [message, setMessage] = useState("");
  const [id, setId] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => () => active.current?.abort(), []);

  async function run() {
    if (active.current) return;
    const controller = new AbortController();
    active.current = controller;
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(150000)]);
    const flow = makeControlFlow();
    setId(flow.flow_id);
    setBusy(true);
    setMessage("Submitting one synthetic flow…");
    try {
      setMessage(await checkPipeline(flow, backendFetch, supabaseRequest, setMessage, signal));
    } catch (error) {
      if (!controller.signal.aborted) {
        setMessage(previous => previous + " " + (signal.aborted
          ? "Verification timed out. Check the flow ID before retrying." : error.message));
      }
    } finally {
      active.current = null;
      setBusy(false);
    }
  }

  return (
    <section className="mb-5 rounded-lg border border-slate-300 dark:border-slate-700 p-4 text-sm">
      <h2 className="font-semibold">Pipeline check</h2>
      <p className="my-2">Sends one synthetic TCP sample with example addresses. This creates a dashboard record and counts toward bot predictions. No laptop traffic is collected.</p>
      <button type="button" disabled={busy} onClick={run} className="rounded-md bg-blue-700 px-3 py-2 font-medium text-white disabled:opacity-60">
        {busy ? "Checking…" : "Run synthetic test"}
      </button>
      {id && <p className="mt-2 break-all font-mono text-xs">{id}</p>}
      <p role="status" className="mt-1">{message}</p>
    </section>
  );
}
