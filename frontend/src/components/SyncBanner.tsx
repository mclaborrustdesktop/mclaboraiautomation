"use client";

import { AlertTriangle, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { formatDateTime } from "@/lib/format";
import type { SyncStatus } from "@/lib/types";

const REFRESH_MS = 10 * 60 * 1000;

/** What the load history says about the refresh: never claim a schedule the history does not show. */
export function refreshNote(s: SyncStatus): string {
  if (s.automatic_refresh) return `refreshed automatically about every ${Math.round(s.refresh_interval_hours ?? s.stale_after_hours ?? 12)} hours`;
  return "automatic refresh is not set up - the office loads a new copy by hand";
}

/** "Information as of ..." for the search-only mirror, with a warning when the last refresh from the office is too old. */
export function SyncBanner({ compact = false }: { compact?: boolean } = {}) {
  const { user, searchOnly } = useAuth();
  const [status, setStatus] = useState<SyncStatus | null>(null);
  useEffect(() => {
    if (!user) return;
    let alive = true;
    const load = () => api.syncStatus().then((s) => { if (alive) setStatus(s); }).catch(() => { /* the demo has no sync */ });
    load();
    const timer = window.setInterval(load, REFRESH_MS);
    return () => { alive = false; window.clearInterval(timer); };
  }, [user]);
  if (!status?.applies) return null;
  const last = status.last_success_at ? formatDateTime(status.last_success_at) : null;
  if (compact) {   // one line for a screen that fills the window (This Week): same warning and wording, no extra row, the full text on hover
    const sev = status.level === "stale" || status.level === "never";
    const aging = status.level === "aging";
    const text = status.level === "fresh" || status.level === undefined ? `Information as of ${last}`
      : status.level === "never" ? `Information may be outdated. Nothing has been loaded from ${status.source} yet.`
        : `${sev ? "Information may be outdated." : "Information is getting old."} Last update: ${last} (${Math.round(status.age_hours ?? 0)} hours ago)`;
    const full = `${text}. ${refreshNote(status)}.${status.last_run?.status === "failed" ? " The latest refresh attempt failed; the office has been notified." : ""}`;
    return (
      <span className={`wk-syncnote ${sev ? "wk-sync-stale" : aging ? "wk-sync-aging" : ""}`} role={sev || aging ? "alert" : "status"} title={full} data-testid="sync-note">{text}</span>
    );
  }
  if (status.level === "fresh" || status.level === undefined) {
    return (
      <div className="flex items-center gap-2 border-b border-slate-200 bg-slate-50 px-4 py-1.5 text-xs text-slate-600 md:px-8" role="status">
        <RefreshCw className="h-3.5 w-3.5 text-slate-400" aria-hidden />
        <span>{searchOnly ? "Search-only copy of " : "Copy of "}{status.source}. Information as of <strong className="font-medium text-slate-800">{last}</strong>; {refreshNote(status)}. Changes are made in the office system.</span>
      </div>
    );
  }
  const severe = status.level === "stale" || status.level === "never";
  return (
    <div className={`flex items-start gap-2 border-b px-4 py-2 text-sm md:px-8 ${severe ? "border-red-200 bg-red-50 text-red-900" : "border-amber-200 bg-amber-50 text-amber-900"}`} role="alert">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden />
      <span>
        <strong className="font-semibold">{severe ? "Information may be outdated." : "Information is getting old."}</strong>{" "}
        {status.level === "never" ? `Nothing has been loaded from ${status.source} yet.` : `Last update from ${status.source}: ${last} (${Math.round(status.age_hours ?? 0)} hours ago; ${refreshNote(status)}).`}
        {status.last_run?.status === "failed" && " The latest refresh attempt failed; the office has been notified."}
      </span>
    </div>
  );
}
