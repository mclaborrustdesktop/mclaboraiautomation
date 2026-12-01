"use client";

import { AlertTriangle, ArrowDownUp, Download, Receipt } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { AppShell, RequireFeature } from "@/components/AppShell";
import { Badge, ErrorBox, Modal, PageHeader, Spinner } from "@/components/ui";
import { api, describeError } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import type { ARFilters, ARInvoice, ARReport, ARRow } from "@/lib/types";

type Sort = "owed" | "name" | "overdue" | "aging" | "legal";

/** Legal-status colour: green = fine, amber = watch, red = in collections/legal. */
function legalTone(id: number | null): "green" | "amber" | "red" | "slate" {
  if (id === 1) return "green"; // Non Legal
  if (id === 2) return "amber"; // Legal
  if (id === null) return "slate";
  return "red"; // Little Hope / No Hope / NOC / Breach
}

export default function AccountsReceivablePage() {
  return (
    <AppShell>
      <RequireFeature feature="financials.view">
        <ARReportBoard />
      </RequireFeature>
    </AppShell>
  );
}

function ARReportBoard() {
  const [data, setData] = useState<ARReport | null>(null);
  const [filters, setFilters] = useState<ARFilters | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // filters
  const [q, setQ] = useState("");
  const [legalStatusId, setLegalStatusId] = useState<string>("");
  const [salesmanId, setSalesmanId] = useState<string>("");
  const [state, setState] = useState<string>("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [sort, setSort] = useState<Sort>("owed");

  // client-side pagination over the fetched (already filtered + sorted) rows
  const [page, setPage] = useState(1);
  const pageSize = 25;

  const [drill, setDrill] = useState<ARRow | null>(null);

  useEffect(() => { api.arFilters().then(setFilters).catch(() => {}); }, []);

  const load = useCallback(async () => {
    setLoading(true); setError(null);
    try {
      const res = await api.accountsReceivable({
        q: q.trim() || undefined,
        legal_status_id: legalStatusId ? Number(legalStatusId) : undefined,
        salesman_id: salesmanId ? Number(salesmanId) : undefined,
        state: state || undefined,
        overdue_only: overdueOnly || undefined,
        sort,
        page: 1,
        page_size: 500,
      });
      setData(res);
      setPage(1);
    } catch (e) { setError(describeError(e)); } finally { setLoading(false); }
  }, [q, legalStatusId, salesmanId, state, overdueOnly, sort]);

  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  const bands = data?.bands ?? [];
  const rows = data?.rows ?? [];
  const summary = data?.summary;
  const pageRows = useMemo(() => rows.slice((page - 1) * pageSize, page * pageSize), [rows, page]);
  const pageCount = Math.max(1, Math.ceil(rows.length / pageSize));

  const toggleSort = (s: Sort) => setSort(s);

  const exportCsv = () => {
    const header = ["Customer", "State", "Legal Status", "Payment Status", "Salesman", "Credit Term",
      ...bands.map((b) => b.label), "Total Owed", "Over Term", "Invoices", "Oldest Invoice"];
    const lines = [header.join(",")];
    for (const r of rows) {
      const cells = [
        r.customer ?? "", r.state ?? "", r.legal_status ?? "", r.payment_status ?? "", r.salesman ?? "",
        r.credit_term_limit ?? "",
        ...bands.map((b) => (r.bands[b.key] ?? 0).toFixed(2)),
        r.total_owed.toFixed(2), r.over_term.toFixed(2), r.invoice_count, r.oldest_invoice ?? "",
      ];
      lines.push(cells.map((c) => {
        const s = String(c);
        return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
      }).join(","));
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = `accounts-receivable-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click(); URL.revokeObjectURL(url);
  };

  if (data && !data.available) {
    return (
      <>
        <PageHeader title="Accounts Receivable" subtitle="Open invoices aged by customer." />
        <div className="card p-10 text-center text-sm text-slate-500">
          {data.message ?? "The Accounts Receivable data has not been loaded on this website yet."}
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader
        title="Accounts Receivable"
        subtitle="Open invoices aged by customer, from the office QuickBooks records. Read-only."
        actions={
          <button className="btn-secondary" onClick={exportCsv} disabled={!rows.length}>
            <Download className="h-4 w-4" /> Export view
          </button>
        }
      />

      {data?.historical && (
        <div role="note" className="mb-4 flex items-start gap-2 rounded-md border border-amber-400 bg-amber-50 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/60 dark:bg-amber-950/40 dark:text-amber-200">
          <span aria-hidden className="mt-0.5">⚠️</span>
          <span>
            <strong>{data.as_of_label ?? `Financial data as of ${data.as_of ?? "an earlier date"}`}.</strong>{" "}
            {data.meta?.note ?? "Historical snapshot — these balances are not current and do not reflect payments or invoices since the as-of date."}
          </span>
        </div>
      )}

      {/* Report totals */}
      <div className="mb-4 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Total amount owed" value={formatMoney(summary?.total_owed, 0)} prominent />
        <Stat label="Customers" value={summary?.customers ?? 0} />
        <Stat label="Open invoices" value={summary?.invoices ?? 0} />
        <Stat label="Over term" value={formatMoney(summary?.over_term, 0)} sub="past credit terms" tone="red" />
        <Stat label="Up to 30 days" value={formatMoney((summary?.bands.u7 ?? 0) + (summary?.bands.u14 ?? 0) + (summary?.bands.u21 ?? 0) + (summary?.bands.u28 ?? 0) + (summary?.bands.u30 ?? 0), 0)} />
        <Stat label="Over 30 days" value={formatMoney((summary?.bands.o30 ?? 0) + (summary?.bands.o60 ?? 0) + (summary?.bands.o90 ?? 0) + (summary?.bands.o120 ?? 0), 0)} tone="amber" />
      </div>

      {/* Legal-status breakdown */}
      {summary && summary.by_legal_status.length > 0 && (
        <div className="mb-4 flex flex-wrap gap-2">
          {summary.by_legal_status.map((l) => (
            <button
              key={l.id ?? "none"}
              onClick={() => setLegalStatusId(legalStatusId === String(l.id) ? "" : String(l.id ?? ""))}
              className={`rounded-full border px-3 py-1 text-xs font-medium transition ${legalStatusId === String(l.id) ? "border-brand-400 bg-brand-50 text-brand-800" : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"}`}
            >
              <Badge tone={legalTone(l.id)}>{l.label ?? "—"}</Badge>
              <span className="ml-1.5 tabular-nums">{l.customers} · {formatMoney(l.total_owed, 0)}</span>
            </button>
          ))}
        </div>
      )}

      {/* Filters */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <input className="input !w-64" placeholder="Search customer…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search customer" />
        <select className="input !w-auto" value={legalStatusId} onChange={(e) => setLegalStatusId(e.target.value)} aria-label="Legal status">
          <option value="">All legal statuses</option>
          {filters?.legal_statuses.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        <select className="input !w-auto" value={salesmanId} onChange={(e) => setSalesmanId(e.target.value)} aria-label="Salesman">
          <option value="">All salesmen</option>
          {filters?.salesmen.map((o) => <option key={o.id} value={o.id}>{o.label}</option>)}
        </select>
        <select className="input !w-auto" value={state} onChange={(e) => setState(e.target.value)} aria-label="State">
          <option value="">All states</option>
          {filters?.states.map((s) => <option key={s} value={s}>{s}</option>)}
        </select>
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={overdueOnly} onChange={(e) => setOverdueOnly(e.target.checked)} /> Overdue only
        </label>
        <select className="input !w-auto" value={sort} onChange={(e) => setSort(e.target.value as Sort)} aria-label="Sort by">
          <option value="owed">Sort: most owed</option>
          <option value="overdue">Sort: most overdue</option>
          <option value="aging">Sort: oldest</option>
          <option value="name">Sort: name</option>
          <option value="legal">Sort: legal status</option>
        </select>
      </div>

      <ErrorBox message={error} />

      {loading ? <Spinner /> : rows.length === 0 ? (
        <div className="card p-10 text-center text-sm text-slate-500">No customers match these filters.</div>
      ) : (
        <div className="card overflow-x-auto">
          <table className="table min-w-[1100px]">
            <thead>
              <tr>
                <SortTh label="Customer" active={sort === "name"} onClick={() => toggleSort("name")} />
                <th>Legal</th>
                {bands.map((b) => <th key={b.key} className="text-right whitespace-nowrap">{b.label}</th>)}
                <SortTh label="Total owed" right active={sort === "owed"} onClick={() => toggleSort("owed")} />
                <SortTh label="Over term" right active={sort === "overdue"} onClick={() => toggleSort("overdue")} />
                <th className="text-right">Term</th>
                <th>Salesman</th>
              </tr>
            </thead>
            <tbody>
              {pageRows.map((r) => (
                <tr key={r.customer_id} className="cursor-pointer" onClick={() => setDrill(r)}>
                  <td className="font-medium whitespace-nowrap">
                    <Link href={`/customers/${r.customer_id}`} className="hover:underline" onClick={(e) => e.stopPropagation()}>{r.customer ?? `#${r.customer_id}`}</Link>
                    {r.on_hold && <Badge tone="red">on hold</Badge>}
                    {r.state && <span className="ml-1 text-xs text-slate-400">{r.state}</span>}
                  </td>
                  <td><Badge tone={legalTone(r.legal_status_id)}>{r.legal_status ?? "—"}</Badge></td>
                  {bands.map((b) => {
                    const v = r.bands[b.key] ?? 0;
                    const over = b.key.startsWith("o");
                    return <td key={b.key} className={`text-right tabular-nums ${v ? (over ? "text-amber-700" : "text-slate-700") : "text-slate-300"}`}>{v ? formatMoney(v, 0) : "—"}</td>;
                  })}
                  <td className="text-right font-semibold tabular-nums">{formatMoney(r.total_owed, 0)}</td>
                  <td className="text-right tabular-nums">{r.over_term ? <span className="text-red-600">{formatMoney(r.over_term, 0)}</span> : "—"}</td>
                  <td className="text-right tabular-nums text-slate-500">{r.credit_term_limit ?? "—"}</td>
                  <td className="whitespace-nowrap text-slate-500">{r.salesman ?? "—"}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-slate-200 bg-slate-50 font-semibold">
                <td>Report total</td>
                <td className="text-xs font-normal text-slate-500">{summary?.customers} customers</td>
                {bands.map((b) => <td key={b.key} className="text-right tabular-nums">{formatMoney(summary?.bands[b.key], 0)}</td>)}
                <td className="text-right tabular-nums">{formatMoney(summary?.total_owed, 0)}</td>
                <td className="text-right tabular-nums text-red-600">{formatMoney(summary?.over_term, 0)}</td>
                <td colSpan={2}></td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}

      {/* Pagination */}
      {rows.length > pageSize && (
        <div className="mt-4 flex items-center justify-between text-sm text-slate-600">
          <span>Showing {(page - 1) * pageSize + 1}–{Math.min(page * pageSize, rows.length)} of {rows.length}</span>
          <div className="flex gap-2">
            <button className="btn-secondary !py-1" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>Previous</button>
            <span className="px-2 py-1">Page {page} / {pageCount}</span>
            <button className="btn-secondary !py-1" disabled={page >= pageCount} onClick={() => setPage((p) => p + 1)}>Next</button>
          </div>
        </div>
      )}

      {drill && <InvoicesModal row={drill} onClose={() => setDrill(null)} />}
    </>
  );
}

function SortTh({ label, right, active, onClick }: { label: string; right?: boolean; active: boolean; onClick: () => void }) {
  return (
    <th className={right ? "text-right" : ""}>
      <button onClick={onClick} className={`inline-flex items-center gap-1 hover:text-slate-900 ${active ? "text-slate-900" : ""}`}>
        {label} <ArrowDownUp className={`h-3 w-3 ${active ? "text-brand-500" : "text-slate-300"}`} />
      </button>
    </th>
  );
}

function Stat({ label, value, sub, tone, prominent }: { label: string; value: string | number; sub?: string; tone?: "red" | "amber"; prominent?: boolean }) {
  const color = tone === "red" ? "text-red-600" : tone === "amber" ? "text-amber-700" : "text-slate-900";
  return (
    <div className={`card px-4 py-3 ${prominent ? "ring-1 ring-brand-200" : ""}`}>
      <div className="text-[11px] font-medium tracking-wide text-slate-500 uppercase">{label}</div>
      <div className={`mt-0.5 ${prominent ? "text-2xl" : "text-xl"} font-semibold tabular-nums ${color}`}>{value}</div>
      {sub && <div className="text-xs text-slate-500">{sub}</div>}
    </div>
  );
}

function InvoicesModal({ row, onClose }: { row: ARRow; onClose: () => void }) {
  const [invoices, setInvoices] = useState<ARInvoice[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api.arInvoices(row.customer_id).then((r) => setInvoices(r.invoices)).catch((e) => setError(describeError(e)));
  }, [row.customer_id]);
  return (
    <Modal title={`${row.customer ?? "Customer"} · open invoices`} onClose={onClose} wide>
      <div className="space-y-3">
        <div className="flex flex-wrap gap-4 text-sm text-slate-600">
          <span>Total owed <strong className="text-slate-900">{formatMoney(row.total_owed)}</strong></span>
          <span>Over term <strong className="text-red-600">{formatMoney(row.over_term)}</strong></span>
          <span>Legal status <Badge tone={legalTone(row.legal_status_id)}>{row.legal_status ?? "—"}</Badge></span>
          <span>Credit term {row.credit_term_limit ?? "—"} days</span>
          {row.phone && <span>· {row.phone}</span>}
        </div>
        <ErrorBox message={error} />
        {!invoices ? <Spinner /> : (
          <table className="table">
            <thead><tr><th>Invoice</th><th>Date</th><th>Due</th><th className="text-right">Aging</th><th className="text-right">Open balance</th><th>Note</th></tr></thead>
            <tbody>
              {invoices.map((inv) => (
                <tr key={inv.id}>
                  <td className="font-medium">{inv.ref_number ?? inv.invoice_num ?? `#${inv.id}`}</td>
                  <td>{formatDate(inv.invoice_date)}</td>
                  <td>{formatDate(inv.due_date)}</td>
                  <td className="text-right tabular-nums">
                    {inv.over_term ? <span className="inline-flex items-center gap-1 text-red-600"><AlertTriangle className="h-3 w-3" />{inv.aging}</span> : inv.aging ?? "—"}
                  </td>
                  <td className="text-right font-medium tabular-nums">{formatMoney(inv.open_balance)}</td>
                  <td className="max-w-[16rem] truncate text-slate-500" title={inv.note ?? undefined}>{inv.note ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </Modal>
  );
}
