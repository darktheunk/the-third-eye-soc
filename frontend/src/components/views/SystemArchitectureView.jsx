import { useOperatorAccess } from "../../context/AuthContext";
import { PipelineCheck } from "./PipelineCheck";

export function SystemArchitectureView({ bots, isLoading }) {
  const operator = useOperatorAccess();
  if (isLoading) return <p>Loading bot metrics…</p>;

  return (
    <section>
      {operator && <PipelineCheck />}
      {!bots?.length && <p>No bot metrics available.</p>}
      <h2 className="mb-4 font-medium">Last reported bot metrics</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {bots?.map(bot => (
          <article key={bot.bot_name} className="rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1A1E27] p-5">
            <h3 className="font-semibold">{bot.display_name || bot.bot_name}</h3>
            <dl className="mt-3 space-y-2 text-sm tabular-nums">
              {[
                ["Status", bot.status],
                ["Last heartbeat", bot.last_heartbeat && new Date(bot.last_heartbeat).toLocaleString()],
                ["Predictions", bot.predictions_count?.toLocaleString()],
                ["Threats detected", bot.threats_detected?.toLocaleString()],
                ["Last latency", bot.predictions_count > 0 && bot.latency_ms != null ? `${bot.latency_ms} ms` : null],
              ].map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3">
                  <dt className="text-slate-500 dark:text-slate-400">{label}</dt>
                  <dd className="text-right">{value ?? "—"}</dd>
                </div>
              ))}
            </dl>
          </article>
        ))}
      </div>
    </section>
  );
}
