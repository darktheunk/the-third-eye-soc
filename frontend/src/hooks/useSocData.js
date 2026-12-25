import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { fetchAlerts, fetchBotMetrics, isSupabaseConfigured } from "../api/supabase";

import { summarize } from "./summarize";

export function useSocData() {
  const [hours, setHours] = useState(0);
  const request = useRef(null);
  const [snapshot, setSnapshot] = useState(null);
  const [error, setError] = useState(null);
  const [isRefreshing, setRefreshing] = useState(false);

  const refresh = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const timeout = setTimeout(() => controller.abort(), 15000);
    setRefreshing(true);
    try {
      if (!isSupabaseConfigured) throw new Error("Supabase is not configured.");
      const [alerts, metrics] = await Promise.allSettled([
        fetchAlerts(hours, controller.signal), fetchBotMetrics(controller.signal),
      ]);
      if (request.current !== controller) return;
      const rows = result => Array.isArray(result.value) ? result.value : null;
      const issues = [];
      if (!rows(alerts)) issues.push("Alerts unavailable");
      if (!rows(metrics)) issues.push("Bot metrics unavailable");
      setError(issues.join(". ") || null);
      setSnapshot({ hours, alerts: rows(alerts), bots: rows(metrics), time: new Date() });
      return !issues.length;
    } catch (err) {
      setError(err.message);
      setSnapshot(null);
      return false;
    } finally {
      clearTimeout(timeout);
      if (request.current === controller) setRefreshing(false);
    }
  }, [hours]);

  useEffect(() => {
    let timer;
    let stopped = false;
    const poll = async () => {
      await refresh();
      if (!stopped) timer = setTimeout(poll, 15000);
    };
    timer = setTimeout(poll, 0);
    return () => {
      stopped = true;
      request.current?.abort();
      request.current = null;
      clearTimeout(timer);
    };
  }, [refresh]);

  const data = useMemo(() => summarize(snapshot?.alerts ?? [], snapshot?.bots, snapshot?.time ?? new Date()), [snapshot]);
  return { ...data, hours, setHours, isLoading: (!snapshot || snapshot.hours !== hours) && !error, isRefreshing, error, refresh,
    available: snapshot?.hours === hours && Boolean(snapshot?.alerts), bots: snapshot?.bots, lastSync: snapshot?.time };
}
