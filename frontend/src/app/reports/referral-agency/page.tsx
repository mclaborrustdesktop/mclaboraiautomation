"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell, RequireFeature } from "@/components/AppShell";
import { ErrorBox, PageHeader, Spinner } from "@/components/ui";
import { api, describeError } from "@/lib/api";
import { formatDate, formatHours } from "@/lib/format";
import type { TrackingSummary } from "@/lib/types";

/* The Access menu's "Referral Agency On Site Report", rebuilt read-only from the synchronized
   tracking data: which payroll company / referral agency is on which site, per week
   (tblTracking.PayrollCoOnSiteID joined to tblPullDownPayrollCoOnSite). */

export default function ReferralAgencyReportPage() {
  return (
    <AppShell>
      <RequireFeature feature="tracking.view">
        <Report />
      </RequireFeature>
    </AppShell>
  );
}

function Report() {
  const [weeks, setWeeks] = useState<string[]>([]);
  const [week, setWeek] = useState("");
  const [rows, setRows] = useState<TrackingSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.trackingWeeks().then((w) => { setWeeks(w.weeks); setWeek(w.current); }).catch((e) => setError(describeError(e)));
  }, []);

  const load = useCallback(async () => {
    if (!week) return;
    setLoading(true); setError(null);
    try {
      const res = await api.tracking({ week_ending_date: week, page_size: 500 });
      setRows(res.items);
    } catch (e) { setError(describeError(e)); } finally { setLoading(false); }
  }, [week]);
  useEffect(() => { load(); }, [load]);

  const groups = useMemo(() => {
    const m = new Map<string, { workers: Set<number>; hours: number; sites: Map<string, number> }>();
    for (const r of rows) {
      const agency = r.payroll_on_site ?? "No payroll company recorded";
      if (!m.has(agency)) m.set(agency, { workers: new Set(), hours: 0, sites: new Map() });
      const g = m.get(agency)!;
      g.workers.add(r.EmployeeID);
      g.hours += r.TotalHours;
      const site = `${r.customer_name} — ${r.site_name}`;
      g.sites.set(site, (g.sites.get(site) ?? 0) + 1);
    }
    return [...m.entries()].sort((a, b) => b[1].workers.size - a[1].workers.size);
  }, [rows]);

  return (
    <>
      <PageHeader
        title="Referral Agency On Site Report"
        subtitle="Which payroll company / referral agency has workers on which site, from the weekly tracking records. Read-only."
        actions={<Link href="/tracking" className="btn-secondary">Open Weekly Tracking</Link>}
      />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <label className="text-sm text-slate-700" htmlFor="rweek">Week ending</label>
        <select id="rweek" className="input !w-auto" value={week} onChange={(e) => setWeek(e.target.value)}>
          {weeks.map((w) => <option key={w} value={w}>{formatDate(w)}</option>)}
        </select>
      </div>
      <ErrorBox message={error} />
      {loading ? <Spinner /> : groups.length === 0 ? (
        <div className="card p-10 text-center text-sm text-slate-500">No assignments for this week.</div>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {groups.map(([agency, g]) => (
            <div key={agency} className="card overflow-hidden">
              <div className="flex items-center justify-between border-b border-[#d8ddd3] bg-[#eef3e6] px-4 py-2.5">
                <div className="text-sm font-bold text-slate-900">{agency}</div>
                <div className="text-xs text-slate-600">{g.workers.size} workers · {formatHours(g.hours)} hrs</div>
              </div>
              <table className="table">
                <thead><tr><th>Customer — site</th><th className="text-right">Workers</th></tr></thead>
                <tbody>
                  {[...g.sites.entries()].sort((a, b) => b[1] - a[1]).map(([site, n]) => (
                    <tr key={site}><td>{site}</td><td className="text-right tabular-nums">{n}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
        </div>
      )}
    </>
  );
}
