import { ArrowUpRight } from "lucide-react";
import { StatCardSkeleton } from "../common/SkeletonLoader";

export const StatCard = ({ stat, isLoading, onClick }) => {
  if (isLoading) return <StatCardSkeleton />;

  const Element = onClick ? "button" : "div";
  const accent = stat.id === "critical_incidents" && Number(stat.value) > 0
    ? "text-rose-600 dark:text-rose-400"
    : "text-slate-950 dark:text-white";

  return (
    <Element
      onClick={onClick}
      title={stat.details}
      className={`first:col-span-2 lg:first:col-span-1 flex flex-col gap-2 bg-white dark:bg-[#1A1E27] p-4 text-left sm:p-5 ${onClick ? "hover:bg-blue-50 dark:hover:bg-slate-800 focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-blue-500" : ""}`}
    >
      <span className="flex w-full justify-between items-center text-sm font-medium text-slate-600 dark:text-slate-300">
        {stat.label}
        {onClick && <ArrowUpRight aria-hidden="true" className="w-4 h-4 shrink-0" />}
      </span>
      <span className={`mt-auto text-3xl font-semibold tracking-tight tabular-nums ${accent}`}>
        {stat.displayValue}
      </span>
      <span className="text-xs text-slate-500 dark:text-slate-400">
        {stat.trend === "Live" ? (stat.id === "security_score" ? "Based on alert severity" : stat.trendLabel) : [stat.trend, stat.trendLabel].join(" ")}
      </span>
    </Element>
  );
};
