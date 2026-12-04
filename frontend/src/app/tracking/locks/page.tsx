"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ErrorBox, PageHeader, Section, Spinner } from "@/components/ui";
import { api, describeError } from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/format";

type LockRow = { week_ending: string; locked: boolean; set_by: string | null; set_at: string | null };

/** The web form of the Access frmLockWeeks datasheet (tblCustomerWeeks.WeekLocked): every tracking week
 *  with its lock state. A locked week refuses tracking changes, exactly like the read-only Access forms. */
export default function LockWeeksPage() {
  return (
    <AppShell>
      <Locks />
    </AppShell>
  );
}

function Locks() {
  const [rows, setRows] = useState<LockRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busyWeek, setBusyWeek] = useState<string | null>(null);

  const load = useCallback(() => {
    api.menuLocks().then((r) => setRows(r.items)).catch((e) => setError(describeError(e)));
  }, []);
  useEffect(load, [load]);

  const toggle = async (row: LockRow) => {
    setBusyWeek(row.week_ending);
    setError(null);
    try {
      await api.setWeekLock(row.week_ending, !row.locked);
      load();
    } catch (e) {
      setError(describeError(e));
    } finally {
      setBusyWeek(null);
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Lock Weeks"
        subtitle="A locked week cannot be changed on the Weekly Tracking screens — the web form of the Access Lock Weeks list. In the office system this set tblCustomerWeeks.WeekLocked."
      />
      <ErrorBox message={error} />
      {rows === null ? (
        <Spinner label="Loading weeks…" />
      ) : (
        <Section title={`${rows.length} tracking weeks`}>
          <table className="table w-full">
            <thead>
              <tr><th>Week Ending Date</th><th>Week is Locked</th><th>Set by</th><th>When</th><th /></tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr key={r.week_ending}>
                  <td>{formatDate(r.week_ending)}</td>
                  <td>{r.locked ? <span className="font-semibold text-red-700">Yes</span> : "No"}</td>
                  <td>{r.set_by ?? "—"}</td>
                  <td>{r.set_at ? formatDateTime(r.set_at) : "—"}</td>
                  <td className="text-right">
                    <button
                      className="btn-secondary !px-2.5 !py-1"
                      disabled={busyWeek === r.week_ending}
                      title="Administrators lock and unlock weeks (the web form of the Access master code)"
                      onClick={() => toggle(r)}
                    >
                      {busyWeek === r.week_ending ? "…" : r.locked ? "Unlock" : "Lock"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Section>
      )}
    </div>
  );
}
