"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/lib/auth";
import "./home-access.css";

/* Legacy Access operations that require SQL write access or office-only tools.
   Shown disabled rather than pretending to work. */
const OFFICE_ONLY = "Office-only Access feature — requires SQL write access not available on the web";

export default function HomePage() {
  return (
    <AppShell>
      <Home />
    </AppShell>
  );
}

function Home() {
  const { logout, accessMode } = useAuth();
  const hasSession = accessMode === "passcode" || accessMode === "login" || accessMode === "device";
  const [today, setToday] = useState("");
  useEffect(() => {
    setToday(new Intl.DateTimeFormat("en-US").format(new Date()));
  }, []);

  return (
    <div className="access-home">
      <div className="access-homegrid">
        {/* ---------- LEFT: Company Policy & tools ---------- */}
        <section className="access-column left-office" aria-label="Company policy and tools">
          <div className="access-column-caption">
            <span>Company Policy</span>
            <button className="access-button mini" type="button" disabled title={OFFICE_ONLY}>
              Edit Policies
            </button>
          </div>
          <div className="access-paper policy-paper">
            <div className="policy-top">
              <div>
                <strong className="red-underline">Industrial Power Group, Inc.</strong>
                <b>87 Middle Street<br />Braintree<br />MA 02184</b>
              </div>
              <div className="policy-organization">
                <mark>Date of Organization in MA:</mark>
                <b>9/18/1997</b>
                <br />
                <br />
                <mark>Tax ID # 04 - 3391639</mark>
              </div>
            </div>
            <div className="policy-address">
              <span className="green-highlight">Office Address &amp; Phone Numbers</span>
              <p>
                South Shore Office: 87 Middle St, Braintree MA<br />
                Metro West Office: 4 Arlington Rd, Needham MA
              </p>
              <p className="policy-contact">
                Toll Free: 1 - 800 - 439 - 3360<br />
                Fax: 1 - 800 - 532 - 0868<br />
                Local: 1 - 617 - 302 - 7157
              </p>
              <small>Hillside EIN: 82-5083788</small>
            </div>
          </div>
          <div className="access-left-actions">
            <button className="access-button" type="button" disabled title={OFFICE_ONLY}>Lock Weeks</button>
            <Link className="access-button" href="/system" title="System status and reference">Knowledge Base</Link>
            <button className="access-button" type="button" disabled title={OFFICE_ONLY}>Delete Blank Employees</button>
            <div className="week-delete">
              <span>Week to Delete:</span>
              <select aria-label="Week to delete" disabled title={OFFICE_ONLY}>
                <option> </option>
              </select>
              <button className="access-button" type="button" disabled title={OFFICE_ONLY}>Delete Week</button>
            </div>
            <Link className="access-button" href="/reminders" title="Personal reminders — saved in this browser only, not shared with staff">Reminders</Link>
            <Link className="access-button" href="/system" title="Does NOT relink the office SQL Server — opens the website's database and sync status">Force SQL Server Relink</Link>
            <Link className="access-button" href="/users" title="Web users and logins">Current Logins</Link>
          </div>
          <label className="access-alert" title="Legacy Access setting (not used on the web)">
            Show Alerts screen when opening the Customer Menu screen{" "}
            <input type="checkbox" defaultChecked disabled aria-label="Show alerts (legacy setting)" />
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
                <button className="access-button" type="button" disabled title={OFFICE_ONLY}>Toggle Arrows</button>
                <div className="access-today">
                  Today&apos;s Date<br />
                  <b suppressHydrationWarning>{today || "…"}</b>
                </div>
                <Link className="access-button" href="/tracking" title="Weekly tracking history">History</Link>
              </div>
              <div className="access-weeklinks">
                <Link className="access-button" href="/tracking?week=last">Last Week</Link>
                <Link className="access-button" href="/tracking?week=this">This Week</Link>
                <Link className="access-button" href="/tracking?week=next">Next Week</Link>
              </div>
            </div>
            <div className="access-server-caption">Connected to approved MC Labor office data (search-only copy)</div>
          </div>
          <div className="access-workbottom">
            <div className="screen-size">
              Screen Size{" "}
              <button className="access-button" type="button" disabled title="Legacy Access display setting">Normal</button>
              <div className="screen-presets">
                {[1, 2, 3, 4].map((n) => (
                  <button key={n} className="access-button" type="button" disabled title="Legacy Access display preset">
                    {n}{"\n"}Save
                  </button>
                ))}
              </div>
            </div>
            <div className="memory-indicator">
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
              disabled
              title={'In Access this opens map files from the office "00 Maps" folder (list kept in tblPullDownMaps) — provide those files to enable it here'}
            >
              <option>&lt;View Map&gt;</option>
            </select>
            <button
              className="access-button mini"
              type="button"
              disabled
              title="In Access this edits the maps list (frmPullDownMaps) — office-only until the maps move to the web"
            >
              Edit
            </button>
          </div>
          <div className="access-column-caption">
            <span>Company History Notes</span>
            <button className="access-button mini" type="button" disabled title={OFFICE_ONLY}>Edit Notes</button>
          </div>
          <div className="access-paper company-history">
            <div className="history-brand">Mc Labor Sources, Inc</div>
            <b>
              Date of Organization &nbsp; 07/11/2003<br />
              Tax ID# &nbsp; 05-0577084<br />
              <mark>First week in Access System: 5/30/2014</mark>
            </b>
            <h4>Payroll History</h4>
            <div className="payroll-history">
              <b>Tri State Staffing, Inc</b><span>09/19/2011 &nbsp; to &nbsp; 12/31/2012</span>
              <b>XcelHR Staffing, Inc</b><span>10/15/2012 &nbsp; to &nbsp; 07/31/2014</span>
              <b>GS Staffing, Inc</b><span>08/02/2014 &nbsp; to &nbsp; 04/10/2015</span>
              <b>Industrial Power Group, Inc.</b><span>4/1/2015 &nbsp; to &nbsp; ????????</span>
            </div>
            <p><strong>Changed from Access to SQL 11/4/2021</strong></p>
            <p className="history-red">All Employees received GS Handbooks at time of Job application</p>
          </div>
          <div className="access-right-actions">
            <Link className="access-button" href="/reports/referral-agency" title="Payroll companies / referral agencies by site, per week">
              Referral Agency<br />On Site Report
            </Link>
            <button className="access-button" type="button" disabled title={OFFICE_ONLY}>
              Update Chrome<br />Driver
            </button>
            <button className="access-button" type="button" disabled title={OFFICE_ONLY}>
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
            <Link className="access-button" href="/employees">Employee Search</Link>
            <Link className="access-button licensed" href="/employees?licensed=true">
              Licensed Employee<br />Search
            </Link>
            <Link className="access-button extra" href="/accounts-receivable">Accounts Receivable</Link>
            <Link className="access-button extra" href="/search">AI Search</Link>
          </div>
        </section>
      </div>
    </div>
  );
}
