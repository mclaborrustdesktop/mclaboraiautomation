"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { api, describeError, downloadTrackingReport } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import { applyZoom, currentZoom, saveZoomPreset, setShowAlerts, showAlertsOn, toggleNavArrows, zoomPresets } from "@/lib/uiprefs";
import "./home-access.css";

type ContentMap = Record<string, { value: string; updated_by: string | null; updated_at: string | null } | null>;
type MapEntry = { id: number; name: string; hyperlink: string; sort: number };
type EditorField = { key: string; label: string; value: string; multiline?: boolean; hint?: string };

/* The printed sheets' original texts (the exact strings of the original MC Labor layout). Every
   editable field falls back to these until an administrator saves a replacement; clearing a field
   and saving brings the printed text back. The LAYOUT itself is fixed in the JSX below and never
   changes — Edit Policies / Edit Notes replace only these individual texts, the way the Access
   frmSettingsBE form edited single fields in tblCompanyPolicies / SettingsBE. */
const SHEET_DEFAULTS: Record<string, string> = {
  "policy.company_name": "Industrial Power Group, Inc.",
  "policy.company_address": "87 Middle Street\nBraintree\nMA 02184",
  "policy.org_date": "9/18/1997",
  "policy.tax_id": "04 - 3391639",
  "policy.offices": "South Shore Office: 87 Middle St, Braintree MA\nMetro West Office: 4 Arlington Rd, Needham MA",
  "policy.phones": "Toll Free: 1 - 800 - 439 - 3360\nFax: 1 - 800 - 532 - 0868\nLocal: 1 - 617 - 302 - 7157",
  "policy.hillside_ein": "82-5083788",
  "history.brand": "Mc Labor Sources, Inc",
  "history.org_date": "07/11/2003",
  "history.tax_id": "05-0577084",
  "history.first_week": "5/30/2014",
  "history.payroll": "Tri State Staffing, Inc | 09/19/2011 to 12/31/2012\nXcelHR Staffing, Inc | 10/15/2012 to 07/31/2014\nGS Staffing, Inc | 08/02/2014 to 04/10/2015\nIndustrial Power Group, Inc. | 4/1/2015 to ????????",
  "history.sql_note": "Changed from Access to SQL 11/4/2021",
  "history.handbook_note": "All Employees received GS Handbooks at time of Job application",
};

const POLICY_FIELDS: Omit<EditorField, "value">[] = [
  { key: "policy.company_name", label: "Company name" },
  { key: "policy.company_address", label: "Company address", multiline: true, hint: "One line per row." },
  { key: "policy.org_date", label: "Date of Organization in MA" },
  { key: "policy.tax_id", label: "Tax ID #" },
  { key: "policy.offices", label: "Office addresses", multiline: true, hint: "One office per line." },
  { key: "policy.phones", label: "Phone numbers", multiline: true, hint: "One number per line." },
  { key: "policy.hillside_ein", label: "Hillside EIN" },
];

const HISTORY_FIELDS: Omit<EditorField, "value">[] = [
  { key: "history.brand", label: "Company name" },
  { key: "history.org_date", label: "Date of Organization" },
  { key: "history.tax_id", label: "Tax ID#" },
  { key: "history.first_week", label: "First week in Access System" },
  { key: "history.payroll", label: "Payroll History", multiline: true, hint: "One payroll company per line: Name | from to to." },
  { key: "history.sql_note", label: "SQL changeover note" },
  { key: "history.handbook_note", label: "Handbook note (red line)" },
];

/** Renders a stored multi-line text with the same <br/> line breaks as the printed sheet. */
function Lines({ text }: { text: string }) {
  const parts = text.split("\n");
  return <>{parts.map((ln, i) => (<Fragment key={i}>{ln}{i < parts.length - 1 && <br />}</Fragment>))}</>;
}

export default function HomePage() {
  return (
    <AppShell>
      <Home />
    </AppShell>
  );
}

function Home() {
  const { logout, accessMode, searchOnly } = useAuth();
  const hasSession = accessMode === "passcode" || accessMode === "login" || accessMode === "device";
  const [today, setToday] = useState("");
  const [content, setContent] = useState<ContentMap>({});
  const [maps, setMaps] = useState<MapEntry[]>([]);
  const [weeks, setWeeks] = useState<string[]>([]);
  const [weekToDelete, setWeekToDelete] = useState("");
  const [alertsOn, setAlertsOn] = useState(true);
  const [msg, setMsg] = useState<{ title: string; text: string } | null>(null);
  const [confirmWeek, setConfirmWeek] = useState<string | null>(null);
  const [confirmBlank, setConfirmBlank] = useState(false);
  const [editor, setEditor] = useState<{ title: string; fields: EditorField[] } | null>(null);
  const [mapsOpen, setMapsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [chromeDlg, setChromeDlg] = useState<"loading" | { error: string } | Awaited<ReturnType<typeof api.menuChromeDriver>> | null>(null);

  const loadContent = useCallback(() => {
    api.menuContent().then(setContent).catch(() => { /* fall back to the printed text */ });
  }, []);
  const loadMaps = useCallback(() => {
    api.menuMaps().then((r) => setMaps(r.items)).catch(() => setMaps([]));
  }, []);

  useEffect(() => {
    setToday(new Intl.DateTimeFormat("en-US").format(new Date()));
    setAlertsOn(showAlertsOn());
    loadContent();
    loadMaps();
    api.trackingWeeks().then((r) => setWeeks(r.weeks)).catch(() => setWeeks([]));
  }, [loadContent, loadMaps]);

  /* ---------- actions, each matching the proven Access behavior ---------- */

  const runDeleteBlank = async () => {
    setBusy(true);
    try {
      const r = await api.deleteBlankEmployees();
      setConfirmBlank(false);
      setMsg({ title: "Delete Blank Records", text: r.message });
    } catch (e) {
      setConfirmBlank(false);
      setMsg({ title: "Delete Blank Employees", text: describeError(e) });
    } finally {
      setBusy(false);
    }
  };

  const runDeleteWeek = async (confirmText: string) => {
    if (!confirmWeek) return;
    setBusy(true);
    try {
      const r = await api.deleteWeek(confirmWeek, confirmText);
      setConfirmWeek(null);
      setWeekToDelete("");
      setMsg({ title: "Delete Week", text: r.message });
    } catch (e) {
      setMsg({ title: "Cannot Delete Week", text: describeError(e) });
    } finally {
      setBusy(false);
    }
  };

  const openChromeDriver = async () => {
    setChromeDlg("loading");
    try {
      setChromeDlg(await api.menuChromeDriver());
    } catch (e) {
      setChromeDlg({ error: describeError(e) });
    }
  };

  const val = (key: string) => content[key]?.value ?? SHEET_DEFAULTS[key];

  const openEditor = (title: string, defs: Omit<EditorField, "value">[]) =>
    setEditor({ title, fields: defs.map((d) => ({ ...d, value: val(d.key) })) });

  const saveContent = async () => {
    if (!editor) return;
    setBusy(true);
    try {
      let changed = 0;
      for (const f of editor.fields) {
        // A field left equal to the printed text stores nothing; a cleared field removes its
        // override (the printed text returns). Only fields that actually changed are written,
        // so editing one text can never touch another.
        const next = f.value.trim() === "" || f.value === SHEET_DEFAULTS[f.key] ? "" : f.value;
        const current = content[f.key]?.value ?? "";
        if (next !== current) {
          await api.setMenuContent(f.key, next);
          changed += 1;
        }
      }
      setEditor(null);
      loadContent();
      setMsg({
        title: editor.title,
        text: changed === 0
          ? "No fields were changed."
          : `${changed} field${changed === 1 ? " was" : "s were"} saved. The sheet keeps its original layout — only the edited text changed. Clearing a field and saving restores the printed text.`,
      });
    } catch (e) {
      setMsg({ title: editor.title, text: describeError(e) });
      loadContent();
    } finally {
      setBusy(false);
    }
  };

  const openMap = (idStr: string) => {
    const entry = maps.find((m) => String(m.id) === idStr);
    if (entry) window.open(entry.hyperlink, "_blank", "noopener,noreferrer");
  };

  const onToggleArrows = () => {
    const on = toggleNavArrows();
    setMsg({
      title: "Toggle Arrows",
      text: `Record-navigation arrows are now ${on ? "ON" : "OFF"} on the search screens. (In Access this toggled the arrows on the Weekly Tracking screen.)`,
    });
  };

  const onPreset = (n: number, e: React.MouseEvent) => {
    if (e.shiftKey) {
      saveZoomPreset(n - 1, currentZoom());
      setMsg({ title: "Screen Size", text: `The current screen size (${currentZoom()}%) was saved to preset ${n}.` });
    } else {
      applyZoom(zoomPresets()[n - 1]);
    }
  };

  const sendTrackingReport = async () => {
    setBusy(true);
    try {
      const { blob, filename, rows } = await downloadTrackingReport();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
      const we = new Date();
      we.setDate(we.getDate() + ((5 - we.getDay() + 7) % 7));  // this week's Friday, like the Access report
      const subject = `Job Assignments for Week Ending ${we.toLocaleDateString("en-US")}`;
      const body = "An Excel workbook is attached to this email that contains all of the job assignments for the current week ending date.\n\n"
        + `(The workbook "${filename}" was just downloaded - attach it to this email. Automatic sending needs an e-mail service.)`;
      window.location.href = `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`;
      setMsg({ title: "Send Tracking Report Email", text: `The Tracking Report workbook (${rows} assignment${rows === 1 ? "" : "s"}) was downloaded as "${filename}" and your e-mail app was opened - attach the file to the e-mail. The Access version attached it automatically through Outlook; automatic sending from the website needs an e-mail service.` });
    } catch (e) {
      setMsg({ title: "Send Tracking Report Email", text: describeError(e) });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="access-home">
      <div className="access-homegrid">
        {/* ---------- LEFT: Company Policy & tools ---------- */}
        <section className="access-column left-office" aria-label="Company policy and tools">
          <div className="access-column-caption">
            <span>Company Policy</span>
            <button
              className="access-button mini"
              type="button"
              onClick={() => openEditor("Edit Policies", POLICY_FIELDS)}
              title="Edit the texts on the Company Policy sheet, field by field (Access: frmSettingsBE / tblCompanyPolicies). The layout never changes; administrators can save."
            >
              Edit Policies
            </button>
          </div>
          {/* The original Company Policy sheet. The layout is fixed; Edit Policies replaces only the texts. */}
          <div className="access-paper policy-paper">
            <div className="policy-top">
              <div>
                <strong className="red-underline">{val("policy.company_name")}</strong>
                <b><Lines text={val("policy.company_address")} /></b>
              </div>
              <div className="policy-organization">
                <mark>Date of Organization in MA:</mark>
                <b>{val("policy.org_date")}</b>
                <br />
                <br />
                <mark>Tax ID # {val("policy.tax_id")}</mark>
              </div>
            </div>
            <div className="policy-address">
              <span className="green-highlight">Office Address &amp; Phone Numbers</span>
              <p><Lines text={val("policy.offices")} /></p>
              <p className="policy-contact"><Lines text={val("policy.phones")} /></p>
              <small>Hillside EIN: {val("policy.hillside_ein")}</small>
            </div>
          </div>
          <div className="access-left-actions">
            <Link className="access-button" href="/tracking/locks" title="Lock or unlock tracking weeks — a locked week cannot be changed (Access: frmLockWeeks)">Lock Weeks</Link>
            <Link className="access-button" href="/system" title="System status and reference">Knowledge Base</Link>
            <button
              className="access-button"
              type="button"
              onClick={() => (searchOnly ? setMsg({ title: "Delete Blank Employees", text: "This site is search-only: deleting records happens in the office." }) : setConfirmBlank(true))}   // Round 66: gated like Delete Week
              title="Deletes employee records with no first and no last name (the Access cleanup; administrators)"
            >
              Delete Blank Employees
            </button>
            <div className="week-delete">
              <span>Week to Delete:</span>
              <select aria-label="Week to delete" value={weekToDelete} onChange={(e) => setWeekToDelete(e.target.value)}>
                <option value=""> </option>
                {weeks.map((w) => <option key={w} value={w}>{w}</option>)}
              </select>
              <button
                className="access-button"
                type="button"
                onClick={() => {
                  // Round 66: gated in the browser like the other write buttons - on the search-only site the request could only get the 423
                  if (searchOnly) setMsg({ title: "Delete Week", text: "This site is search-only: deleting a week happens in the office." });
                  else if (!weekToDelete) setMsg({ title: "Missing Information", text: "Please select a Week to Delete." });
                  else setConfirmWeek(weekToDelete);
                }}
                title="Deletes the selected week's tracking assignments (Access: cmdDeleteWeek; administrators with delete rights)"
              >
                Delete Week
              </button>
            </div>
            <Link className="access-button" href="/reminders" title="Personal reminders — saved in this browser only, not shared with staff">Reminders</Link>
            <Link className="access-button" href="/system" title="Does NOT relink the office SQL Server — opens the website's database and sync status">Force SQL Server Relink</Link>
            <Link className="access-button" href="/users" title="Web users and logins">Current Logins</Link>
          </div>
          <label className="access-alert" title="When on, the Customers screen shows current system alerts (Access: SettingsFE.ShowAlerts; saved in this browser)">
            Show Alerts screen when opening the Customer Menu screen{" "}
            <input
              type="checkbox"
              checked={alertsOn}
              onChange={(e) => { setAlertsOn(e.target.checked); setShowAlerts(e.target.checked); }}
              aria-label="Show alerts when opening the Customers screen"
            />
          </label>
        </section>

        {/* ---------- CENTER: Work area ---------- */}
        <section className="access-column work-office" aria-label="MC Labor central work area">
          <div className="access-workarea">
            <div className="access-workarea-bar">
              Work Area
              <div className="access-workarea-tools">
                <button
                  className="access-button"
                  type="button"
                  disabled
                  title={'In Access this opens "Work Area.pdf" from the office "00 Help" folder — provide that file to enable it here'}
                >
                  PDF Map
                </button>
                {/* Same links the original Access buttons open (verified in the frmMenu VBA). */}
                <a
                  className="access-button"
                  href="https://www.randymajors.org/zipcodegmap?x=-70.3060000&y=42.7940000&cx=-70.3060000&cy=42.7940000&zoom=9&zipcodes=show&counties=show"
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Opens the ZIP-code boundary map (randymajors.org) — the same link as the Access button"
                >
                  Zip Code 1
                </a>
                <a
                  className="access-button"
                  href="https://www.unitedstateszipcodes.org/"
                  target="_blank"
                  rel="noopener noreferrer"
                  title="Opens unitedstateszipcodes.org — the same link as the Access button"
                >
                  Zip Code 2
                </a>
              </div>
            </div>
            <div className="access-hero">
              <div className="access-hero-title">
                Mc Labor Sources, Inc.
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                className="access-eagle"
                src="/brand/mc-eagle.png"
                alt="Bald eagle flanked by the United States and Ireland flags"
              />
              <div className="access-version">
                Version 5.46.1<br />June 2, 2014
              </div>
            </div>
            <div className="access-week-controls">
              <div className="access-week-row">
                <button
                  className="access-button"
                  type="button"
                  onClick={onToggleArrows}
                  title="Shows or hides the record-navigation arrows on the search screens (Access: toggled the arrows on the Weekly Tracking screen)"
                >
                  Toggle Arrows
                </button>
                <div className="access-today">
                  Today&apos;s Date<br />
                  <b suppressHydrationWarning>{today || "…"}</b>
                </div>
                <Link className="access-button" href="/tracking" title="Weekly tracking history">History</Link>
              </div>
              <div className="access-weeklinks">
                <Link className="access-button" href="/tracking/week?week=last" title="The Access Weekly Tracking screen, set to last week's Friday">Last Week</Link>
                <Link className="access-button" href="/tracking/week?week=this" title="The Access Weekly Tracking screen (frmTrackingEdit), set to this week's Friday - rebuilt from the original form">This Week</Link>
                <Link className="access-button" href="/tracking/week?week=next" title="The Access Weekly Tracking screen, set to next week's Friday">Next Week</Link>
              </div>
            </div>
            <div className="access-server-caption">Connected to approved MC Labor office data (search-only copy)</div>
          </div>
          <div className="access-workbottom">
            <div className="screen-size">
              Screen Size{" "}
              <button className="access-button" type="button" onClick={() => applyZoom(100)} title="Normal size (100%) — Access restored the normal window size">Normal</button>
              <div className="screen-presets">
                {[1, 2, 3, 4].map((n) => (
                  <button
                    key={n}
                    className="access-button"
                    type="button"
                    onClick={(e) => onPreset(n, e)}
                    title={`Applies saved screen-size preset ${n}. Shift+click saves the current size to this preset. (Access saved window sizes the same way.)`}
                  >
                    {n}{"\n"}Save
                  </button>
                ))}
              </div>
            </div>
            <div className="memory-indicator" title="Access showed the front-end file's size here (196 of 2000 MB) — kept for reference; a web page has no file size">
              Size MB &nbsp; Max<br />
              <span>196 &nbsp;&nbsp; 2000</span>
            </div>
            <Link className="access-button" href="/system" title="Does NOT fix Access system resources — opens the website's system status">Fix System Resource</Link>
          </div>
        </section>

        {/* ---------- RIGHT: Company history & searches ---------- */}
        <section className="access-column right-office" aria-label="Company history and searches">
          <div className="access-map-controls">
            <select
              aria-label="Select map view"
              value=""
              onChange={(e) => { openMap(e.target.value); e.target.value = ""; }}
              title={maps.length ? "Opens the selected map (Access: tblPullDownMaps)" : 'No maps have been added yet — use Edit to add map links (Access read these from the office "00 Maps" folder)'}
            >
              <option value="">&lt;View Map&gt;</option>
              {maps.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
            </select>
            <button
              className="access-button mini"
              type="button"
              onClick={() => setMapsOpen(true)}
              title="Edit the View Map list (Access: frmPullDownMaps). Administrators can save."
            >
              Edit
            </button>
          </div>
          <div className="access-column-caption">
            <span>Company History Notes</span>
            <button
              className="access-button mini"
              type="button"
              onClick={() => openEditor("Edit Notes", HISTORY_FIELDS)}
              title="Edit the texts on the Company History Notes sheet, field by field (Access: frmSettingsBE / SettingsBE.CompanyHistoryNotes). The layout never changes; administrators can save."
            >
              Edit Notes
            </button>
          </div>
          {/* The original Company History sheet. The layout is fixed; Edit Notes replaces only the texts. */}
          <div className="access-paper company-history">
            <div className="history-brand">{val("history.brand")}</div>
            <b>
              Date of Organization &nbsp; {val("history.org_date")}<br />
              Tax ID# &nbsp; {val("history.tax_id")}<br />
              <mark>First week in Access System: {val("history.first_week")}</mark>
            </b>
            <h4>Payroll History</h4>
            <div className="payroll-history">
              {val("history.payroll").split("\n").filter((ln) => ln.trim()).map((ln, i) => {
                const [name, period = ""] = ln.split("|").map((s) => s.trim());
                const span = period.split(/\s+to\s+/);
                return (
                  <Fragment key={i}>
                    <b>{name}</b>
                    <span>{span.length === 2 ? <>{span[0]} &nbsp; to &nbsp; {span[1]}</> : period}</span>
                  </Fragment>
                );
              })}
            </div>
            <p><strong>{val("history.sql_note")}</strong></p>
            <p className="history-red">{val("history.handbook_note")}</p>
          </div>
          <div className="access-right-actions">
            <Link className="access-button" href="/reports/referral-agency" title="Payroll companies / referral agencies by site, per week">
              Referral Agency<br />On Site Report
            </Link>
            <button
              className="access-button"
              type="button"
              onClick={openChromeDriver}
              disabled={busy}
              title="Checks the office Selenium chromedriver against Google's official driver list (Access: basUpdateChromeDriver). The update itself runs on the office PC with the provided updater tool; this screen shows the real status."
            >
              Update Chrome<br />Driver
            </button>
            <button
              className="access-button"
              type="button"
              onClick={sendTrackingReport}
              disabled={busy}
              title="Builds this week's Tracking Report workbook (the Access ExportView.xlsx), downloads it, and opens your e-mail app. Automatic sending needs an e-mail service."
            >
              Send Tracking Report<br />Email
            </button>
            {hasSession ? (
              <button className="access-button" type="button" onClick={logout} title="Sign out and return to the access screen">
                Exit Database
              </button>
            ) : (
              <button className="access-button" type="button" disabled title="No sign-in in the open demo preview">
                Exit Database
              </button>
            )}
            <Link className="access-button" href="/customers">Customer Search</Link>
            <Link className="access-button" href="/employees/search" title="The Access Employee Search screen (frmEmployeeSearch3)">Employee Search</Link>
            <Link className="access-button licensed" href="/employees?licensed=true">
              Licensed Employee<br />Search
            </Link>
            <Link className="access-button extra" href="/accounts-receivable">Accounts Receivable</Link>
            <Link className="access-button extra" href="/search">AI Search</Link>
          </div>
        </section>
      </div>

      {/* ---------- Access-style message box ---------- */}
      {msg && (
        <div className="menu-overlay" onClick={() => setMsg(null)}>
          <div className="menu-msgbox" onClick={(e) => e.stopPropagation()} role="alertdialog" aria-label={msg.title}>
            <div className="menu-msgbox-title">{msg.title}</div>
            <div className="menu-msgbox-body">{msg.text}</div>
            <div className="menu-msgbox-actions">
              <button className="access-button" type="button" onClick={() => setMsg(null)}>OK</button>
            </div>
          </div>
        </div>
      )}

      {/* ---------- Delete Week confirmation (the Access prompt, with typed confirmation) ---------- */}
      {confirmWeek && (
        <DeleteWeekDialog week={confirmWeek} busy={busy} onCancel={() => setConfirmWeek(null)} onConfirm={runDeleteWeek} />
      )}

      {/* ---------- Delete Blank Employees confirmation ---------- */}
      {confirmBlank && (
        <div className="menu-overlay" onClick={() => setConfirmBlank(false)}>
          <div className="menu-msgbox" onClick={(e) => e.stopPropagation()} role="alertdialog" aria-label="Delete Blank Employees">
            <div className="menu-msgbox-title">Delete Blank Employees</div>
            <div className="menu-msgbox-body">
              This deletes employee records that have no first name and no last name — the same cleanup the Access button ran
              (DELETE FROM tblEmployee WHERE first and last name are empty). Blank records that still have tracking rows or notes are skipped.
              <br /><br />Continue?
            </div>
            <div className="menu-msgbox-actions">
              <button className="access-button" type="button" disabled={busy} onClick={runDeleteBlank}>{busy ? "Deleting…" : "Yes"}</button>
              <button className="access-button" type="button" disabled={busy} onClick={() => setConfirmBlank(false)}>No</button>
            </div>
          </div>
        </div>
      )}

      {/* ---------- Update Chrome Driver: real status of the office Selenium driver (Access: basUpdateChromeDriver) ---------- */}
      {chromeDlg && (
        <div className="menu-overlay" onClick={() => setChromeDlg(null)}>
          <div className="menu-msgbox menu-editor" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Update Chrome Driver">
            <div className="menu-msgbox-title">Update Chrome Driver</div>
            <div className="menu-msgbox-body">
              <p className="menu-note">
                In Access this button updates chromedriver.exe in the office PC&apos;s SeleniumBasic folder to match the
                installed Chrome — the driver behind the Datapay payroll sign-in and the research-search automation
                (basUpdateChromeDriver). A website cannot update the office PC; this screen shows the real status, and
                the office updater tool does the actual work.
              </p>
              {chromeDlg === "loading" ? (
                <p>Checking Google&apos;s official driver list…</p>
              ) : "error" in chromeDlg ? (
                <p>{chromeDlg.error}</p>
              ) : (
                <>
                  <p>
                    <b>Driver Google currently offers (for the newest stable Chrome):</b>{" "}
                    {chromeDlg.list_reachable ? (chromeDlg.stable ?? "unknown") : "the official list is not reachable right now"}
                  </p>
                  {chromeDlg.for_office_chrome && (
                    <p>
                      <b>Matching driver for the office PC&apos;s Chrome (version {chromeDlg.for_office_chrome.milestone}):</b>{" "}
                      {chromeDlg.for_office_chrome.version ?? "none found"}
                    </p>
                  )}
                  {chromeDlg.office ? (() => {
                    const o = chromeDlg.office;
                    // Three different things, never conflated: a check installs nothing; an update into a
                    // test folder does not touch the office driver; only an update into the SeleniumBasic
                    // folder is the real thing. The SeleniumBasic driver counts as updated ONLY when that
                    // machine reports an update with the SeleniumBasic folder as its target.
                    const realTarget = !o.target || /\\SeleniumBasic\\?$/i.test(o.target);
                    const kind = o.action === "update"
                      ? (realTarget
                        ? "UPDATED the SeleniumBasic driver on that machine"
                        : `TEST installation into ${o.target} — the SeleniumBasic driver was NOT changed`)
                      : "check only — nothing was installed";
                    return (
                      <p>
                        <b>Last report from</b> {o.computer}
                        {o.reported_at ? `, ${new Date(o.reported_at + "Z").toLocaleString("en-US")}` : ""} ({kind}):
                        {" "}Chrome {o.chrome_version ?? "?"}, driver {o.driver_version?.trim() ? o.driver_version : "none"} —{" "}
                        {o.result}
                      </p>
                    );
                  })() : (
                    <p><b>Office PC:</b> has not reported yet — the SeleniumBasic driver&apos;s state is unknown until the office machine runs the updater.</p>
                  )}
                  <p className="menu-note">
                    To check or update the driver, run on the office PC:
                    {" "}<code>tools\chromedriver-update\Update-ChromeDriver.ps1</code> (add <code>-Install</code> to
                    update — it performs the exact Access update from Google&apos;s official list, backs up the old
                    driver first, and reports the result back to this screen).
                  </p>
                </>
              )}
            </div>
            <div className="menu-msgbox-actions">
              <button className="access-button" type="button" onClick={() => setChromeDlg(null)}>OK</button>
            </div>
          </div>
        </div>
      )}

      {/* ---------- Edit Policies / Edit Notes: field editors over the fixed printed sheets ---------- */}
      {editor && (
        <div className="menu-overlay" onClick={() => setEditor(null)}>
          <div className="menu-msgbox menu-editor" onClick={(e) => e.stopPropagation()} role="dialog" aria-label={editor.title}>
            <div className="menu-msgbox-title">{editor.title}</div>
            <div className="menu-msgbox-body">
              <p className="menu-note">
                Each box edits one text on the sheet — the sheet&apos;s layout never changes
                (Access kept these in {editor.title === "Edit Policies" ? "tblCompanyPolicies" : "SettingsBE"}).
                Clear a box and Save to restore its printed text. Only changed boxes are saved.
              </p>
              <div className="menu-fields">
                {editor.fields.map((f, i) => {
                  const set = (value: string) =>
                    setEditor({ ...editor, fields: editor.fields.map((x, j) => (j === i ? { ...x, value } : x)) });
                  return (
                    <label key={f.key} className="menu-field">
                      <span>{f.label}{f.hint ? <small> — {f.hint}</small> : null}</span>
                      {f.multiline ? (
                        <textarea value={f.value} rows={Math.min(6, Math.max(3, f.value.split("\n").length + 1))}
                                  onChange={(e) => set(e.target.value)} />
                      ) : (
                        <input type="text" value={f.value} onChange={(e) => set(e.target.value)} />
                      )}
                    </label>
                  );
                })}
              </div>
            </div>
            <div className="menu-msgbox-actions">
              <button className="access-button" type="button" disabled={busy} onClick={saveContent}>{busy ? "Saving…" : "Save"}</button>
              <button className="access-button" type="button" disabled={busy} onClick={() => setEditor(null)}>Cancel</button>
            </div>
          </div>
        </div>
      )}

      {/* ---------- View Map list editor (Access: frmPullDownMaps) ---------- */}
      {mapsOpen && (
        <MapsEditor maps={maps} onClose={() => { setMapsOpen(false); loadMaps(); }} onError={(t) => setMsg({ title: "Edit Maps", text: t })} />
      )}
    </div>
  );
}

function DeleteWeekDialog({ week, busy, onCancel, onConfirm }: { week: string; busy: boolean; onCancel: () => void; onConfirm: (text: string) => void }) {
  const [text, setText] = useState("");
  return (
    <div className="menu-overlay" onClick={onCancel}>
      <div className="menu-msgbox" onClick={(e) => e.stopPropagation()} role="alertdialog" aria-label="Delete Week?">
        <div className="menu-msgbox-title">Delete Week?</div>
        <div className="menu-msgbox-body">
          This will delete the data for <b>{week}</b> in these tables:
          <br />Tracking
          <br /><span className="menu-note">(In Access this also cleared the Customer Weeks and Project Weeks tables; those are office-only and are not on the website.)</span>
          <br /><br />It will NOT delete any of the employee adjustments for the week, like sick hours, vacation hours, advances, per diem, etc.
          <br /><br />Type <b>DELETE</b> to continue (the web form of the Access master code):
          <input className="menu-confirm-input" value={text} onChange={(e) => setText(e.target.value)} aria-label="Type DELETE to confirm" />
        </div>
        <div className="menu-msgbox-actions">
          <button className="access-button" type="button" disabled={busy || text.trim().toUpperCase() !== "DELETE"} onClick={() => onConfirm(text)}>
            {busy ? "Deleting…" : "Delete Week"}
          </button>
          <button className="access-button" type="button" disabled={busy} onClick={onCancel}>Cancel</button>
        </div>
      </div>
    </div>
  );
}

function MapsEditor({ maps, onClose, onError }: { maps: MapEntry[]; onClose: () => void; onError: (text: string) => void }) {
  const [items, setItems] = useState<MapEntry[]>(maps);
  const [name, setName] = useState("");
  const [link, setLink] = useState("");
  const [busy, setBusy] = useState(false);

  const refresh = () => api.menuMaps().then((r) => setItems(r.items)).catch(() => undefined);

  const add = async () => {
    setBusy(true);
    try {
      await api.createMenuMap({ name: name.trim(), hyperlink: link.trim() });
      setName("");
      setLink("");
      refresh();
    } catch (e) {
      onError(describeError(e));
    } finally {
      setBusy(false);
    }
  };

  const remove = async (id: number) => {
    setBusy(true);
    try {
      await api.deleteMenuMap(id);
      refresh();
    } catch (e) {
      onError(describeError(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="menu-overlay" onClick={onClose}>
      <div className="menu-msgbox menu-editor" onClick={(e) => e.stopPropagation()} role="dialog" aria-label="Edit View Map list">
        <div className="menu-msgbox-title">View Map list</div>
        <div className="menu-msgbox-body">
          <p className="menu-note">
            In Access this list (tblPullDownMaps) pointed at map files in the office &quot;00 Maps&quot; folder. On the web each entry
            is a link; office map files work here once they are made available to the website. Administrators can save.
          </p>
          {items.length === 0 ? (
            <p>No maps added yet.</p>
          ) : (
            <ul className="menu-maplist">
              {items.map((m) => (
                <li key={m.id}>
                  <a href={m.hyperlink} target="_blank" rel="noopener noreferrer">{m.name}</a>
                  <button className="access-button mini" type="button" disabled={busy} onClick={() => remove(m.id)}>Remove</button>
                </li>
              ))}
            </ul>
          )}
          <div className="menu-mapform">
            <input placeholder="Map name" value={name} onChange={(e) => setName(e.target.value)} aria-label="Map name" />
            <input placeholder="https://…" value={link} onChange={(e) => setLink(e.target.value)} aria-label="Map link" />
            <button className="access-button" type="button" disabled={busy || !name.trim() || !link.trim()} onClick={add}>Add</button>
          </div>
        </div>
        <div className="menu-msgbox-actions">
          <button className="access-button" type="button" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}
