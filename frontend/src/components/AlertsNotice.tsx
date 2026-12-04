"use client";

import { AlertTriangle } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { formatDateTime } from "@/lib/format";
import { showAlertsOn } from "@/lib/uiprefs";

/** The web form of the Access "Show Alerts screen when opening the Customer Menu screen" setting
 *  (SettingsFE.ShowAlerts): when it is on, this screen surfaces the current system alerts. The office
 *  tblAlerts table is not part of the 33 synchronized tables, so the website's alerts are its own:
 *  an outdated data copy, or a failed refresh. Nothing shows when there is nothing to report. */
export function AlertsNotice() {
  const [alerts, setAlerts] = useState<string[]>([]);
  useEffect(() => {
    if (!showAlertsOn()) return;
    api.syncStatus().then((s) => {
      const found: string[] = [];
      if (s.applies && (s.level === "stale" || s.level === "never")) {
        found.push(`The office data copy is outdated — last refreshed ${s.last_success_at ? formatDateTime(s.last_success_at) : "never"}.`);
      }
      if (s.applies && s.last_run && s.last_run.status === "failed") {
        found.push(`The last refresh from the office system failed (${formatDateTime(s.last_run.started_at)}).`);
      }
      setAlerts(found);
    }).catch(() => { /* the demo has no sync */ });
  }, []);
  if (alerts.length === 0) return null;
  return (
    <div className="mb-3 rounded-[2px] border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900" role="alert">
      <div className="mb-1 flex items-center gap-2 font-semibold"><AlertTriangle className="h-4 w-4" aria-hidden /> Alerts</div>
      <ul className="list-inside list-disc">
        {alerts.map((a) => <li key={a}>{a}</li>)}
      </ul>
      <div className="mt-1 text-xs text-amber-700">Shown because &quot;Show Alerts screen&quot; is on (Home screen). The office alerts list (tblAlerts) is not synchronized to the website.</div>
    </div>
  );
}
