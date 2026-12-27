import React, { useState } from "react";
import {
  Lock,
  Mail,
  FileCode2,
  Hammer,
  ShieldAlert,
  Play,
  Pause,
  ArrowRight,
  Search,
  Clock,
  Radio,

} from "lucide-react";
import { FeedSkeleton } from "../common/SkeletonLoader";
import { Tooltip } from "../common/Tooltip";

const iconTypeMap = {
  lock: Lock,
  mail: Mail,
  file: FileCode2,
  hammer: Hammer,
};

const severityBadgeStyles = {
  Critical: "bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-400 border-rose-200/80 dark:border-rose-800/60",
  High: "bg-orange-50 dark:bg-orange-950/60 text-orange-700 dark:text-orange-400 border-orange-200/80 dark:border-orange-800/60",
  Medium: "bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-400 border-amber-200/80 dark:border-amber-800/60",
  Low: "bg-blue-50 dark:bg-blue-950/60 text-blue-700 dark:text-cyan-300 border-blue-200/80 dark:border-blue-800/60",
};

const severityDotStyles = {
  Critical: "bg-rose-500",
  High: "bg-orange-500",
  Medium: "bg-amber-500",
  Low: "bg-blue-500",
};

function age(item, pausedAt) {
  const seconds = Math.floor(((pausedAt ?? Date.now()) - Date.parse(item.raw?.created_at)) / 1000);
  if (!Number.isFinite(seconds) || seconds < 0) return item.timestamp;
  if (seconds < 60) return seconds + "s ago";
  if (seconds < 3600) return Math.floor(seconds / 60) + "m ago";
  if (seconds < 86400) return Math.floor(seconds / 3600) + "h ago";
  return Math.floor(seconds / 86400) + "d ago";
}

export const ThreatFeed = ({ isLoading, onSelectThreat, items = [] }) => {
  const [paused, setPaused] = useState(null);
  const isLiveActive = paused === null;
  const [filterSeverity, setFilterSeverity] = useState("All");
  const [searchQuery, setSearchQuery] = useState("");
  const [pausedAt, setPausedAt] = useState(null);

  if (isLoading) {
    return <FeedSkeleton />;
  }

  const filteredFeed = (paused ?? items).filter((item) => {
    const matchesSeverity =
      filterSeverity === "All" || item.severity.toLowerCase() === filterSeverity.toLowerCase();
    const matchesSearch =
      item.title.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.source.toLowerCase().includes(searchQuery.toLowerCase()) ||
      item.destination.toLowerCase().includes(searchQuery.toLowerCase());
    return matchesSeverity && matchesSearch;
  });

  return (
    <div className="bg-white dark:bg-[#121216] rounded-lg border border-slate-200/80 dark:border-white/[0.08] transition-all duration-300 flex flex-col h-full min-h-[500px]">
      
      {/* HEADER */}
      <div className="px-4 py-3 flex-wrap border-b border-slate-100 dark:border-zinc-800/80 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <div className="p-2 rounded-xl bg-rose-50 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400 border border-rose-100 dark:border-rose-800/60 shadow-xs">
            <Radio className="w-4 h-4" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-[15px] font-semibold text-slate-900 dark:text-[#fafafa] leading-none">
                Alert feed
              </h2>
              {isLiveActive && <span className="rounded-full size-2 bg-emerald-500" />}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
              {isLiveActive ? "15s refresh" : "Updates paused"}
            </p>
          </div>
        </div>

        {/* Live Stream Toggle */}
        <Tooltip content={isLiveActive ? "Pause incoming telemetry feed" : "Resume live telemetry stream"} position="left">
          <button
            onClick={() => { setPaused(isLiveActive ? items : null); setPausedAt(Date.now()); }}
            aria-label="Toggle telemetry stream"
            className={`flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-semibold border transition-all active:scale-95 shadow-xs ${
              isLiveActive
                ? "bg-emerald-50 dark:bg-emerald-950/50 text-emerald-700 dark:text-emerald-400 border-emerald-200/80 dark:border-emerald-800/60"
                : "bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-400 border-slate-200 dark:border-slate-700"
            }`}
          >
            {isLiveActive ? (
              <>
                <Pause className="w-3 h-3" />
                <span className="text-[11px] font-mono font-bold">Pause</span>
              </>
            ) : (
              <>
                <Play className="w-3 h-3" />
                <span className="text-[11px] font-mono font-bold">Resume</span>
              </>
            )}
          </button>
        </Tooltip>
      </div>

      {/* FILTER & SEARCH SUBBAR */}
      <div className="px-3 py-2.5 flex-wrap bg-slate-50/80 dark:bg-[#101013]/80 border-b border-slate-100 dark:border-zinc-800/80 flex items-center justify-between gap-2">
        <div className="relative flex-1 min-w-[130px]">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            aria-label="Filter alerts" placeholder="IP or host"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-8 pr-2 py-1 text-xs rounded-lg bg-white dark:bg-[#121216] border border-slate-200 dark:border-slate-700 text-slate-800 dark:text-slate-200 placeholder-slate-400 focus:outline-none focus:ring-1 focus:ring-blue-500 font-mono"
          />
        </div>

        {/* Severity filter pills */}
        <div className="flex items-center gap-1">
          {["All", "Critical", "High", "Medium", "Low"].map((sev) => (
            <button
              key={sev} aria-pressed={filterSeverity === sev}
              onClick={() => setFilterSeverity(sev)}
              className={`px-2 py-0.5 rounded-lg text-[10.5px] font-bold transition-colors ${
                filterSeverity === sev
                  ? "bg-slate-900 dark:bg-cyan-800 text-white shadow-xs"
                  : "text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-200/60 dark:hover:bg-slate-800"
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      {/* FEED ITEMS LIST */}
      <div className="flex-1 overflow-y-auto min-h-[310px] max-h-[420px] divide-y divide-zinc-100 dark:divide-zinc-800 custom-scrollbar">
        {filteredFeed.length === 0 ? (
          <div className="h-48 flex flex-col items-center justify-center text-slate-400 text-xs">
            <ShieldAlert className="w-8 h-8 text-slate-300 dark:text-slate-600 mb-2" />
            No threats match the current search filter
          </div>
        ) : (
          filteredFeed.map((item) => {
            const IconComponent = iconTypeMap[item.iconType] || ShieldAlert;
            const badgeClass = severityBadgeStyles[item.severity] || "bg-slate-50 text-slate-700";
            const dotClass = severityDotStyles[item.severity] || "bg-slate-400";

            return (
              <button
                key={item.id}
                onClick={() => onSelectThreat(item)}
                className="w-full text-left px-4 py-3 hover:bg-cyan-50 dark:hover:bg-cyan-400/5 transition-colors flex items-center justify-between gap-2 group"
              >
                {/* Left: Threat Icon & Details */}
                <div className="flex items-center gap-3 min-w-0">
                  <div
                    className={`w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0 transition-transform group-hover:scale-105 ${
                      item.severity === "Critical"
                        ? "bg-rose-100/80 dark:bg-rose-950/60 text-rose-600 dark:text-rose-400"
                        : item.severity === "High"
                        ? "bg-orange-100/80 dark:bg-orange-950/60 text-orange-600 dark:text-orange-400"
                        : item.severity === "Medium"
                        ? "bg-amber-100/80 dark:bg-amber-950/60 text-amber-600 dark:text-amber-400"
                        : "bg-blue-100/80 dark:bg-blue-950/60 text-blue-600 dark:text-cyan-300"
                    }`}
                  >
                    <IconComponent className="w-4 h-4" />
                  </div>

                  <div className="min-w-0">
                    <div className="text-xs font-bold text-slate-900 dark:text-[#fafafa] tracking-tight group-hover:text-blue-600 dark:group-hover:text-blue-400 transition-colors truncate">
                      {item.title}
                    </div>
                    
                    <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400 font-mono mt-0.5 truncate">
                      <span className="text-slate-700 dark:text-slate-300 font-medium">{item.source}</span>
                      <span className="text-slate-400 dark:text-slate-600">→</span>
                      <span className="text-slate-800 dark:text-slate-200 font-medium flex items-center gap-1">
                        <span>{item.destinationFlag}</span>
                        <span>{item.destination}</span>
                      </span>
                    </div>
                  </div>
                </div>

                {/* Right: Severity Badge & Relative Timestamp */}
                <div className="flex flex-col items-end gap-1 flex-shrink-0">
                  <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full border flex items-center gap-1 ${badgeClass}`}>
                    <span className={`w-1.5 h-1.5 rounded-full ${dotClass}`} />
                    {item.severity}
                  </span>
                  <span className="text-[10px] text-slate-400 dark:text-slate-500 flex items-center gap-1 font-mono">
                    <Clock aria-label={item.timestamp} className="w-2.5 h-2.5" />
                    {age(item, isLiveActive ? null : pausedAt)}
                  </span>
                </div>
              </button>
            );
          })
        )}
      </div>

      {/* FOOTER */}
      <div className="p-3.5 bg-slate-50 dark:bg-[#101013] border-t border-slate-100 dark:border-zinc-800/80 flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
        <span className="text-[11px] font-mono">
          Showing {filteredFeed.length} alerts
        </span>
        <button
          disabled={!filteredFeed.length} onClick={() => onSelectThreat(filteredFeed[0])}
          className="text-xs font-bold text-blue-600 dark:text-cyan-300 hover:underline flex items-center gap-1"
        >
          <span>Inspect first alert</span>
          <ArrowRight className="w-3.5 h-3.5" />
        </button>
      </div>

    </div>
  );
};
