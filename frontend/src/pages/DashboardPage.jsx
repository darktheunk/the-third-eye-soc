import { useOperatorAccess } from "../context/AuthContext";
import { LaptopLink } from "../components/dashboard/LaptopLink";
import "@fontsource-variable/geist";
import "@fontsource-variable/geist-mono";
import "./dashboard.css";
import { AlertDrawer } from "../components/dashboard/AlertDrawer";
import React, { useState } from "react";
import { motion } from "framer-motion";
import { Navbar } from "../components/layout/Navbar";
import { PageHeader } from "../components/layout/PageHeader";
import { StatCard } from "../components/dashboard/StatCard";
import { WorldMapWidget } from "../components/dashboard/WorldMapWidget";
import { ThreatFeed } from "../components/dashboard/ThreatFeed";
import { ThreatTrendChart } from "../components/dashboard/ThreatTrendChart";
import { ThreatDistributionChart } from "../components/dashboard/ThreatDistributionChart";
import { SecurityInsightPanel } from "../components/dashboard/SecurityInsightPanel";
import { IncidentsView } from "../components/views/IncidentsView";
import { SystemArchitectureView } from "../components/views/SystemArchitectureView";

import { Toast } from "../components/common/Toast";
import { AIAssistantBot } from "../components/dashboard/AIAssistantBot";

import { useSocData } from "../hooks/useSocData";

// Framer motion stagger animation variants
const containerVariants = {
  hidden: { opacity: 0 },
  show: {
    opacity: 1,
    transition: {
      staggerChildren: 0.07,
      delayChildren: 0.05,
    },
  },
};

const itemVariants = {
  hidden: { opacity: 0, y: 18 },
  show: {
    opacity: 1,
    y: 0,
    transition: {
      duration: 0.35,
      ease: [0.16, 1, 0.3, 1],
    },
  },
};

export const DashboardPage = () => {
  const [selected, select] = useState(null);
  const [activeTab, setActiveTab] = useState("overview");
  const [toastMessage, setToastMessage] = useState(null);
  const [toastType, setToastType] = useState("success");
  const operator = useOperatorAccess();
  const { stats, feed, open, trend, distribution, insight, isLoading, error, refresh, isRefreshing, available, lastSync, bots, hours, setHours } = useSocData();

  const showToast = (message, type = "success") => {
    setToastMessage(message);
    setToastType(type);
  };

  const handleRefresh = async () => {
    const ok = await refresh();
    if (ok === undefined) return;
    showToast(ok ? "Dashboard refreshed" : "Some data could not be refreshed", ok ? "success" : "error");
  };

  const handleExport = (format = "csv") => {
    if (format === "json") {
      const dataStr = "data:text/json;charset=utf-8," + encodeURIComponent(JSON.stringify({ stats, feed, trend, distribution }, null, 2));
      const downloadAnchor = document.createElement("a");
      downloadAnchor.setAttribute("href", dataStr);
      downloadAnchor.setAttribute("download", `TheThirdEYE_SOC_Export_${new Date().toISOString().slice(0, 10)}.json`);
      document.body.appendChild(downloadAnchor);
      downloadAnchor.click();
      downloadAnchor.remove();
      showToast("Exported TheThirdEYE raw telemetry JSON payload.", "info");
    } else if (format === "pdf") {
      window.print();
      showToast("Opening TheThirdEYE executive PDF print briefing...", "info");
    } else {
      const headers = "Metric,Value,Scope\n";
      const rows = stats.map((s) => `"${s.label}","${s.displayValue}","${s.trendLabel}"`).join("\n");
      const csvBlob = new Blob([headers + rows], { type: "text/csv;charset=utf-8;" });
      const url = URL.createObjectURL(csvBlob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `TheThirdEYE_SOC_Summary_${new Date().toISOString().slice(0, 10)}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      showToast("TheThirdEYE SOC summary report (CSV) downloaded successfully.", "success");
    }
  };

  const handleActionToggle = (actionTitle, completed) => {
    if (completed) {
      showToast(`Action item marked complete: "${actionTitle}"`, "success");
    } else {
      showToast(`Action item reopened: "${actionTitle}"`, "info");
    }
  };

  return (
    <div className="soc xl:pl-52 min-h-screen bg-zinc-50 dark:bg-[#09090b] text-slate-800 dark:text-[#E4E6EB] flex flex-col antialiased selection:bg-blue-500/20 selection:text-blue-500 transition-colors duration-300 relative">
      
      {/* TOP NAVBAR */}
      {selected && <AlertDrawer item={selected} close={() => select(null)} />}
      <Navbar feed={available ? feed : []} onSelectThreat={select} activeTab={activeTab} onTabChange={setActiveTab} activeIncidents={open.length} alerts={available ? open : null} />

      {/* MAIN CONTENT WRAPPER */}
      <main className="flex-1 max-w-[1600px] w-full mx-auto px-4 sm:px-6 lg:px-6 py-6 relative z-10">
        
        {/* PAGE HEADER TOOLBAR */}
        <PageHeader
          activeTab={activeTab}
          onRefresh={handleRefresh}
          isRefreshing={isRefreshing}
          lastSyncTime={available ? lastSync.toLocaleTimeString() : null}
          count={feed.length}
          hours={hours}
          onRangeChange={setHours}
          onExport={handleExport}
        />

        <div className="mb-4 flex flex-wrap justify-end items-center gap-2 text-xs">
          {operator && <LaptopLink />}
          <span>Requires the collector on this device</span>
          <a href="http://127.0.0.1:8765/" target="_blank" rel="noopener noreferrer"
            className="rounded-lg border border-slate-400 px-3 py-2 font-semibold hover:underline">
            Open local monitor ↗
          </a>
        </div>

        {error && (
          <div className="mb-5 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900/70 dark:bg-rose-950/30 dark:text-rose-200">
            {error}
          </div>
        )}

        {/* OVERVIEW DASHBOARD VIEW WITH FRAMER MOTION ANIMATION */}
        {(isLoading || available) && activeTab === "overview" && (
          <motion.div
            variants={containerVariants}
            initial="hidden"
            animate="show"
            className="space-y-4"
          >
            {/* ROW OF 5 STAT CARDS */}
            <motion.section variants={itemVariants} aria-label="Security Operations Key Metrics">
              <div className="grid grid-cols-2 lg:grid-cols-5 gap-3">
                {stats.map((stat) => (
                  <StatCard
                    key={stat.id}
                    stat={stat} trend={trend}
                    isLoading={isLoading}
                    onClick={
                      stat.id === "critical_incidents" ? () => setActiveTab("incidents") :
                      stat.id === "active_threats" ? () => setActiveTab("threat-feed") : undefined
                    }
                  />
                ))}
              </div>
            </motion.section>

            {/* TWO-COLUMN: GLOBAL THREAT MAP & LIVE THREAT FEED */}
            <motion.section variants={itemVariants} aria-label="Live Threat Map and Telemetry Feed">
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-stretch">
                
                {/* Left (Larger): Global Threat Activity World Map */}
                <div className="lg:col-span-7 2xl:col-span-8 flex flex-col">
                  <WorldMapWidget key={hours} isLoading={isLoading} alerts={feed} />
                </div>

                {/* Right (Smaller): Live Threats Feed */}
                <div className="lg:col-span-5 2xl:col-span-4 flex flex-col">
                  <ThreatFeed key={hours}
                    isLoading={isLoading}
                    items={feed}
                    onSelectThreat={select} />
                </div>

              </div>
            </motion.section>

            {/* BOTTOM ROW: THREE COLUMNS */}
            <motion.section variants={itemVariants} aria-label="Trend Analytics and Security Insights">
              <div className="grid grid-cols-1 md:grid-cols-2 2xl:grid-cols-3 gap-4">
                
                {/* Threat Trend 24h Area Chart */}
                <div className="flex flex-col">
                  <ThreatTrendChart isLoading={isLoading} data={trend} />
                </div>

                {/* Threat Distribution Donut Chart */}
                <div className="flex flex-col">
                  <ThreatDistributionChart isLoading={isLoading} data={distribution} total={feed.length} />
                </div>

                {/* Security Insight Panel */}
                <div className="flex flex-col">
                  <SecurityInsightPanel
                    isLoading={isLoading}
                    insight={insight}
                    onActionToggle={handleActionToggle}
                  />
                </div>

              </div>
            </motion.section>

          </motion.div>
        )}

        {/* AUXILIARY TAB VIEWS */}
        {(isLoading || available) && activeTab === "threat-feed" && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              <div className="lg:col-span-5">
                <ThreatFeed onSelectThreat={select} key={hours} isLoading={isLoading} items={feed} />
              </div>
              <div className="lg:col-span-7">
                <WorldMapWidget key={hours} isLoading={isLoading} alerts={feed} />
              </div>
            </div>
          </div>
        )}

        {available && activeTab === "incidents" && (
          <IncidentsView onBackToOverview={() => setActiveTab("overview")} items={feed} />
        )}

        {activeTab === "system-status" && (
          <SystemArchitectureView bots={bots} isLoading={isLoading} />
        )}




      </main>

      {/* TOAST ALERTS */}
      <Toast
        message={toastMessage}
        type={toastType}
        onClose={() => setToastMessage(null)}
      />

      <AIAssistantBot />
    </div>
  );
};
