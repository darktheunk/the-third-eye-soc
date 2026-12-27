import { alertLimit } from "../../api/supabase";
import { RotateCw } from "lucide-react";

const titles = {
  overview: "Security overview",
  "threat-feed": "Threat feed",
  incidents: "Incidents",
  "system-status": "AI architecture",
};

export function PageHeader({ activeTab, onRefresh, isRefreshing, lastSyncTime, count, hours, onRangeChange, onExport }) {
  return (
    <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{titles[activeTab]}</h1>
        {lastSyncTime && activeTab !== "system-status" && (
          <p className="text-xs mt-1 text-slate-500 dark:text-slate-400">
            {count === alertLimit ? `Latest ${alertLimit} alerts` : `${count} alerts loaded`} · Updated {lastSyncTime}
          </p>
        )}
      </div>
      <div className="flex items-center flex-wrap gap-2 text-xs font-medium">
        {activeTab !== "system-status" && (
          <select aria-label="Alert time range" value={hours} onChange={event => onRangeChange(Number(event.target.value))}
            className="rounded-lg border border-slate-300 dark:border-zinc-800 bg-white dark:bg-[#121216] p-2">
            <option value={0}>Latest alerts</option>
            <option value={24}>Last 24 hours</option>
            <option value={168}>Last 7 days</option>
            <option value={720}>Last 30 days</option>
          </select>
        )}
        <button onClick={onRefresh} disabled={isRefreshing} className="flex items-center gap-2 rounded-lg bg-cyan-800 text-white dark:bg-cyan-300 dark:text-zinc-950 px-3 py-2">
          <RotateCw className={`size-4 ${isRefreshing ? "animate-spin" : ""}`} /> Refresh
        </button>
        <select aria-label="Export dashboard" className="rounded-lg border border-slate-300 dark:border-zinc-800 bg-white dark:bg-[#121216] p-2"
          disabled={!lastSyncTime} value="" onChange={event => onExport(event.target.value)}>
          <option value="" disabled>Export</option>
          <option value="csv">Summary CSV</option>
          <option value="json">Alerts JSON</option>
          <option value="pdf">Print / PDF</option>
        </select>
      </div>
    </div>
  );
}
