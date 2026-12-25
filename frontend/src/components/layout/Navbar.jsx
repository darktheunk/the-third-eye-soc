import { Wordmark } from "../common/Wordmark";
import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Bell,
  ChevronDown,
  CheckCircle2,
  LogOut
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { ThemeToggle } from "./ThemeToggle";
import { ModeToggle } from "./ModeToggle";
import { Tooltip } from "../common/Tooltip";
import { navTabs } from "../../data/mockData";

export const Navbar = ({ activeTab, onTabChange, activeIncidents = 0 }) => {
  const navigate = useNavigate();
  const { user, signOut } = useAuth();

  const [showNotifications, setShowNotifications] = useState(false);
  const [showUserMenu, setShowUserMenu] = useState(false);
  const [isSigningOut, setIsSigningOut] = useState(false);
  const [confirmSignOut, setConfirmSignOut] = useState(false);

  const [notifications, setNotifications] = useState([
    {
      id: "n-1",
      title: "Critical Ransomware Alarm",
      description: "Automated isolation initiated for SERVER-01",
      time: "2m ago",
      type: "critical",
    },
    {
      id: "n-2",
      title: "WAF Rule Triggered",
      description: "Over 4,000 requests throttled from AS49505",
      time: "14m ago",
      type: "warning",
    },
    {
      id: "n-3",
      title: "Daily Security Briefing Ready",
      description: "AI Summary report for Jul 31, 2026 compiled",
      time: "1h ago",
      type: "info",
    },
  ]);

  const clearNotification = (id) => {
    setNotifications((prev) => prev.filter((n) => n.id !== id));
  };

  const handleSignOut = async () => {
    if (!confirmSignOut) {
      setConfirmSignOut(true);
      return;
    }
    setIsSigningOut(true);
    try {
      await signOut();
      navigate("/login");
    } finally {
      setIsSigningOut(false);
    }
  };

  const profile = React.useRef(null);
  const trigger = React.useRef(null);
  const [failedPhoto, setFailedPhoto] = useState(null);
  const metadata = user?.user_metadata;
  const userEmail = user?.email || "";
  const userName = [metadata?.full_name, metadata?.name, metadata?.user_name, userEmail.split("@")[0]]
    .find(value => typeof value === "string" && value.trim())?.trim() || "Account";
  const userRole = user?.app_metadata?.role;
  const photo = [metadata?.avatar_url, metadata?.picture]
    .find(value => typeof value === "string" && value.startsWith("https://"));
  const words = userName.split(/[\s._-]+/).filter(Boolean);
  const initials = (words.length > 1
    ? Array.from(words[0])[0] + Array.from(words.at(-1))[0]
    : Array.from(userName).slice(0, 2).join("")).toUpperCase();
  const colors = ["#254b94", "#155e62", "#69419a", "#914320", "#873456"];
  const colorIndex = Array.from(user?.id || userName).reduce(
    (sum, char) => (sum * 31 + char.codePointAt(0)) % colors.length, 0
  );

  const avatar = (
    <span aria-hidden="true" style={{ backgroundColor: colors[colorIndex] }}
      className="relative grid size-full place-items-center overflow-hidden rounded-full font-semibold text-white">
      {initials}
      {photo && photo !== failedPhoto && (
        <img src={photo} alt="" referrerPolicy="no-referrer" onError={() => setFailedPhoto(photo)}
          className="absolute inset-0 size-full object-cover" />
      )}
    </span>
  );

  React.useEffect(() => {
    if (!showUserMenu) return;
    const dismiss = (event) => {
      if (!profile.current?.contains(event.target)) setShowUserMenu(false);
    };
    const escape = (event) => {
      if (event.key === "Escape") {
        setShowUserMenu(false);
        trigger.current?.focus();
      }
    };
    document.addEventListener("pointerdown", dismiss);
    document.addEventListener("focusin", dismiss);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("pointerdown", dismiss);
      document.removeEventListener("focusin", dismiss);
      document.removeEventListener("keydown", escape);
    };
  }, [showUserMenu]);

  return (
    <header className="sticky top-0 z-40 bg-white/95 dark:bg-[#0B0E14]/95 border-b border-slate-200/80 dark:border-white/[0.08] shadow-xs backdrop-blur-md transition-colors duration-300">
      <div className="max-w-[1600px] mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          
          {/* LEFT: Brand Logo & Navigation */}
          <div className="flex items-center gap-8">
            <button type="button" onClick={() => onTabChange("overview")} aria-label="TheThirdEYE overview">
              <Wordmark />
            </button>

            {/* Nav Tabs */}
            <nav className="hidden xl:flex items-center gap-1">
              {navTabs.map((tab) => {
                const isActive = activeTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    id={`nav-tab-${tab.id}`}
                    onClick={() => onTabChange(tab.id)}
                    className={`relative px-3.5 py-2 rounded-xl text-xs font-semibold transition-all duration-150 flex items-center gap-2 ${
                      isActive
                        ? "text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/40 shadow-xs"
                        : "text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-800/60"
                    }`}
                  >
                    <span>{tab.label}</span>
                    { (tab.id === 'incidents' ? activeIncidents > 0 : tab.count !== undefined) && (
                      <span
                        className={`text-[10px] px-1.5 py-0.2 rounded-full font-bold ${
                          isActive
                            ? "bg-blue-600 text-white"
                            : "bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-400"
                        }`}
                      >
                        {tab.id === 'incidents' ? activeIncidents : tab.count}
                      </span>
                    )}
                    {isActive && (
                      <span className="absolute bottom-0 left-3 right-3 h-0.5 bg-blue-600 dark:bg-blue-400 rounded-full" />
                    )}
                  </button>
                );
              })}
            </nav>
          </div>

          {/* RIGHT: Live Pulse, Theme Toggle, Notification Bell, User Avatar */}
          <div className="flex items-center gap-1 sm:gap-3">
            
            {/* Live Telemetry Pulse / Mode Toggle */}
            <ModeToggle />

            {/* THEME TOGGLE BUTTON (Sun/Moon) */}
            <ThemeToggle />

            {/* NOTIFICATION BELL WITH POPUP */}
            <div className="relative">
              <Tooltip content="Security notifications" position="bottom">
                <button
                  id="notification-bell-btn"
                  onClick={() => {
                    setShowNotifications(!showNotifications);
                    setShowUserMenu(false);
                  }}
                  aria-label="View security notifications"
                  className="relative p-2 rounded-xl text-slate-600 dark:text-slate-300 hover:text-slate-900 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 border border-slate-200/80 dark:border-white/[0.08] shadow-xs active:scale-95 transition-all duration-150 focus:outline-none focus-visible:ring-2 focus-visible:ring-blue-500/40"
                >
                  <Bell className="w-4 h-4" />
                  {notifications.length > 0 && (
                    <span className="absolute top-1.5 right-1.5 flex h-2.5 w-2.5">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-rose-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-rose-500 border-2 border-white dark:border-slate-900"></span>
                    </span>
                  )}
                </button>
              </Tooltip>

              {/* Notifications Dropdown */}
              {showNotifications && (
                <div className="fixed inset-x-3 top-16 sm:absolute sm:inset-x-auto sm:right-0 sm:top-auto sm:mt-2 sm:w-96 bg-white dark:bg-[#1A1E27] rounded-2xl shadow-2xl border border-slate-200/90 dark:border-white/[0.08] py-3 z-50 animate-in fade-in zoom-in-95 duration-150 backdrop-blur-xl">
                  <div className="px-4 py-2 border-b border-slate-100 dark:border-slate-800 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-slate-800 dark:text-slate-100 text-xs uppercase tracking-wider">
                        Security Alerts
                      </span>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-100 dark:bg-rose-950/60 text-rose-700 dark:text-rose-400">
                        {notifications.length} New
                      </span>
                    </div>
                    {notifications.length > 0 && (
                      <button
                        onClick={() => setNotifications([])}
                        className="text-xs text-blue-600 dark:text-blue-400 hover:underline font-semibold"
                      >
                        Clear all
                      </button>
                    )}
                  </div>

                  <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800 custom-scrollbar">
                    {notifications.length === 0 ? (
                      <div className="py-8 text-center text-slate-400 text-xs">
                        <CheckCircle2 className="w-8 h-8 mx-auto text-emerald-500 mb-2 opacity-80" />
                        No unread security alerts
                      </div>
                    ) : (
                      notifications.map((n) => (
                        <div
                          key={n.id}
                          className="px-4 py-3 hover:bg-slate-50 dark:hover:bg-slate-800/50 transition-colors flex items-start justify-between gap-3 group"
                        >
                          <div className="flex items-start gap-2.5">
                            <div
                              className={`w-2 h-2 mt-1.5 rounded-full flex-shrink-0 ${
                                n.type === "critical"
                                  ? "bg-rose-500 shadow-glow-red"
                                  : n.type === "warning"
                                  ? "bg-amber-500 shadow-glow-yellow"
                                  : "bg-blue-500 shadow-glow-blue"
                              }`}
                            />
                            <div>
                              <div className="text-xs font-bold text-slate-900 dark:text-slate-100">
                                {n.title}
                              </div>
                              <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 leading-relaxed">
                                {n.description}
                              </div>
                              <span className="text-[10px] text-slate-400 font-mono mt-1 inline-block">
                                {n.time}
                              </span>
                            </div>
                          </div>
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              clearNotification(n.id);
                            }}
                            className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 text-xs p-1"
                            aria-label="Dismiss alert"
                          >
                            ×
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>

            <div ref={profile} className="relative">
              <button
                ref={trigger}
                type="button"
                id="user-profile-btn"
                aria-label={`Account for ${userName}`}
                aria-expanded={showUserMenu}
                aria-controls={showUserMenu ? "account-panel" : undefined}
                onClick={() => {
                  setShowUserMenu(!showUserMenu);
                  setShowNotifications(false);
                  setConfirmSignOut(false);
                }}
                className="flex min-h-11 min-w-11 items-center justify-center gap-2.5 rounded-lg p-1 sm:pr-2 hover:bg-slate-100 aria-expanded:bg-slate-100 dark:hover:bg-slate-800 dark:aria-expanded:bg-slate-800 focus-visible:ring-2 focus-visible:ring-blue-500"
              >
                <span className="size-9 shrink-0 text-sm">{avatar}</span>
                <span className="hidden sm:block max-w-32 truncate text-sm font-medium">{userName}</span>
                <ChevronDown aria-hidden="true" className={`hidden sm:block size-4 text-slate-500 transition-transform ${showUserMenu ? "rotate-180" : ""}`} />
              </button>
              {showUserMenu && (
                <div id="account-panel" className="absolute right-0 mt-2 w-72 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#1A1E27] shadow-lg">
                  <div className="flex items-center gap-3 p-4">
                    <span className="size-12 shrink-0 text-lg">{avatar}</span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold" title={userName}>{userName}</p>
                      {userEmail && <p className="truncate text-xs text-slate-600 dark:text-slate-400" title={userEmail}>{userEmail}</p>}
                      {userRole && <p className="mt-1 truncate text-xs capitalize text-slate-600 dark:text-slate-400">{userRole}</p>}
                    </div>
                  </div>
                  <div className="border-t border-slate-200 dark:border-slate-700 p-1.5">
                    <button type="button" disabled={isSigningOut} onClick={handleSignOut}
                      className="flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/30">
                      <LogOut className="size-4" />
                      {isSigningOut ? "Signing out…" : confirmSignOut ? "Confirm sign out" : "Sign out"}
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Mobile Sub-Navigation */}
        <div className="flex xl:hidden overflow-x-auto py-2 border-t border-slate-100 dark:border-slate-800 gap-1 custom-scrollbar">
          {navTabs.map((tab) => {
            const isActive = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => onTabChange(tab.id)}
                className={`px-3 py-1.5 rounded-xl text-xs font-semibold whitespace-nowrap flex items-center gap-1.5 ${
                  isActive
                    ? "text-blue-600 dark:text-blue-400 bg-blue-50 dark:bg-blue-950/50"
                    : "text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                }`}
              >
                <span>{tab.label}</span>
                { (tab.id === 'incidents' ? activeIncidents > 0 : tab.count !== undefined) && (
                  <span
                    className={`text-[10px] px-1.5 py-0.2 rounded-full ${
                      isActive ? "bg-blue-600 text-white" : "bg-slate-200 dark:bg-slate-800 text-slate-600 dark:text-slate-400"
                    }`}
                  >
                    {tab.id === 'incidents' ? activeIncidents : tab.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

      </div>
    </header>
  );
};
