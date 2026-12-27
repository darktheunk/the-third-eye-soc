import { ArrowUpRight, Bot, CheckCircle, Radio, ShieldAlert, Activity } from "lucide-react";
import { StatCardSkeleton } from "../common/SkeletonLoader";

const metrics = {
  alerts: [Activity, "threats"],
  active_threats: [Radio, "active"],
  critical_incidents: [ShieldAlert, "critical"],
  resolved: [CheckCircle, "resolved"],
  healthy_bots: [Bot],
};

export const StatCard = ({ stat, trend, isLoading, onClick }) => {
  if (isLoading) return <StatCardSkeleton />;

  const [Icon, series] = metrics[stat.id];
  const values = series ? trend.map(bucket => bucket[series]) : [];
  const peak = Math.max(1, ...values);
  const Element = onClick ? "button" : "div";
  const accent = stat.id === "critical_incidents" && Number(stat.value) > 0
    ? "text-rose-600 dark:text-rose-400"
    : "text-slate-950 dark:text-white";

  return (
    <Element
      onClick={onClick}
      title={stat.details}
      className={`rounded-xl border border-zinc-200 dark:border-zinc-800 first:col-span-2 lg:first:col-span-1 flex flex-col gap-2 bg-white dark:bg-[#121216] p-4 text-left sm:p-4 ${onClick ? "hover:bg-blue-50 dark:hover:bg-slate-800 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500" : ""}`}
    >
      <span className="flex w-full justify-between items-center gap-2 text-[13px] font-medium text-slate-600 dark:text-slate-300">
        <Icon size={15} className="shrink-0" /><span className="flex-1">{stat.label}</span>
        {onClick && <ArrowUpRight aria-hidden="true" className="w-4 h-4 shrink-0" />}
      </span>
      <span className={`flex w-full gap-2 items-center justify-between mt-auto text-3xl font-semibold tracking-tight tabular-nums ${accent}`}>
        {stat.displayValue}
        {values.length > 0 && (
          <svg viewBox="0 0 72 26" className={`w-[42%] max-w-20 ${stat.id === "critical_incidents" ? accent : "text-cyan-600 dark:text-cyan-300"}`} role="img" aria-label="Loaded alerts by creation hour over the last 24 hours">
            <title>Loaded alerts by creation hour · Last 24 hours</title>
            <polyline points={values.map((value, i) => `${i * 3 + 1},${24 - value / peak * 22}`).join(" ")}
              fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
          </svg>
        )}
      </span>
      <span className="text-xs text-slate-500 dark:text-slate-400">
        {stat.trendLabel}
      </span>
    </Element>
  );
};
