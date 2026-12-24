import sys as _sys; _sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__))); import tw_guard; tw_guard.require_isolated()  # never the shared backend/web_auth.db
"""Pass 25 (2026-12-10): the Health Ins label follows qryEmployeeHealthInsuranceAlarm (black / normal, red / bold), and a
double-click on an employee's last name follows OpenEmployeeFaceSheet: the two Access messages, then the uploaded file opens.
Isolated test data and test bytes only.   python tw_pass25_browser.py <isolated db>     (backend started with the test keys:
SYNC_API_KEY=<48 x 's'> UPLOAD_API_KEY=<48 x 'u'> start_isolated_backend.py - without them the office-upload endpoint does not exist and the face-sheet upload gets 404)"""
import json
import re
import sqlite3
import sys
import urllib.request

from playwright.sync_api import sync_playwright

FE, BE = "http://localhost:3000", "http://127.0.0.1:8000"
DB = sys.argv[1]
KEY = "u" * 48
RES = []


def check(name, ok, detail=""):
    RES.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name} {str(detail)[:260]}")


def api(path):
    with urllib.request.urlopen(BE + path) as r:
        return json.loads(r.read().decode())


def sql(q, args=()):
    c = sqlite3.connect(DB)
    try:
        cur = c.execute(q, args)
        c.commit()
        return cur.fetchall()
    finally:
        c.close()


scr = api("/api/tracking/edit-screen")
week = scr["week_ending"]
data = {c["CustomerID"]: api(f"/api/tracking/edit-screen?week={week}&customer_id={c['CustomerID']}") for c in scr["assigned_customers"]}
busy = max(data, key=lambda k: len(data[k]["rows"]))
# an employee whose face sheet is not in the isolated store yet (an earlier run of this suite leaves its test file there), with a last name unique on the sheet
def _has_sheet(e):
    old = sql("SELECT EmployeeFolder FROM tblEmployee WHERE EmployeeID = ?", (e,))[0][0]
    sql("UPDATE tblEmployee SET EmployeeFolder = 'X:\probe' WHERE EmployeeID = ?", (e,))
    try:
        return api(f"/api/tracking/employee-face-sheet/{e}?check=true").get("ok") is True
    finally:
        sql("UPDATE tblEmployee SET EmployeeFolder = ? WHERE EmployeeID = ?", (old, e))


_lasts = [r.get("last") for r in data[busy]["rows"]]
row = next(r for r in data[busy]["rows"] if r.get("employee_id") and r.get("last") and _lasts.count(r["last"]) == 1 and not _has_sheet(r["employee_id"]))
eid, last = row["employee_id"], row["last"]
keep = sql("SELECT EmployeeFolder, MaxWeekEndingDate, HealthInsuranceTurnOffAlarm FROM tblEmployee WHERE EmployeeID = ?", (eid,))[0]
BYTES = b"PK\x03\x04 pass 25 isolated test face sheet"

with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1920, "height": 1080})
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    ax = lambda n: pg.locator(f'[data-ax="{n}"]').first  # noqa: E731

    def msgbox(timeout=20000):
        d = pg.locator('[role=alertdialog][aria-label="Microsoft Access"]')
        d.wait_for(timeout=timeout)
        t, m = d.locator(".axs-dialogtitle").inner_text().strip(), d.locator(".axs-dialogbody").inner_text().strip()
        d.get_by_role("button", name="OK").click(); pg.wait_for_timeout(300)
        return t, m

    def load(cid=None):
        pg.goto(f"{FE}/tracking/week?week={week}", wait_until="networkidle")
        if cid is None:
            pg.wait_for_timeout(800); return
        for _ in range(3):
            try:
                with pg.expect_response(lambda r: "edit-screen" in r.url and f"customer_id={cid}" in r.url, timeout=10000):
                    ax("cboCustomerSelectDropDown").select_option(str(cid))
                pg.wait_for_timeout(1200)
                return
            except Exception:  # noqa: BLE001
                ax("cboCustomerSelectDropDown").select_option(""); pg.wait_for_timeout(500)

    def label_style():
        return ax("lblHealthIns").evaluate("e => { const s = getComputedStyle(e); return [s.color, s.fontWeight]; }")

    def last_cell():
        return pg.locator("tbody tr:not([data-new-row]) td").filter(has_text=re.compile(rf"^\s*{re.escape(last)}\s*$")).first

    try:
        # ---------------- Health Ins label
        sql("DELETE FROM tblEmployeeHealthInsurance")
        sql("UPDATE tblEmployee SET MaxWeekEndingDate = '2026-06-05 00:00:00', HealthInsuranceTurnOffAlarm = 0 WHERE EmployeeID = ?", (eid,))
        load()
        col, fw = label_style()
        check("Health Ins: no employee in qryEmployeeHealthInsuranceAlarm -> black, normal weight", col == "rgb(0, 0, 0)" and fw == "400", (col, fw))
        sql("INSERT INTO tblEmployeeHealthInsurance (EmployeeID, EmployeeHealthInsuranceDate, EmployeeHealthInsuranceCost, EmployeeHealthInsuranceCostEmployee) "
            "VALUES (?, '2026-07-01 00:00:00', 120, 0)", (eid,))
        load()
        col, fw = label_style()
        check("Health Ins: a paid health row later than the employee's last week -> red, bold", col == "rgb(255, 0, 0)" and fw == "700", (col, fw))
        sql("UPDATE tblEmployee SET HealthInsuranceTurnOffAlarm = 1 WHERE EmployeeID = ?", (eid,))
        load()
        col, fw = label_style()
        check("Health Ins: the employee's alarm turned off -> black again", col == "rgb(0, 0, 0)" and fw == "400", (col, fw))
        check("Health Ins: the screen receives a yes / no only, never a health row",
              set(k for k in api(f"/api/tracking/edit-screen?week={week}") if "health" in k.lower()) == {"health_ins_alarm"})

        # ---------------- employee face sheet
        sql("UPDATE tblEmployee SET EmployeeFolder = NULL WHERE EmployeeID = ?", (eid,))
        load(busy)
        last_cell().dblclick()
        t, m = msgbox()
        check("Face sheet: no employee folder -> Access message 1", t == "Open Employee Face Sheet Failed" and
              m == "The folder path has not been created.  Please use the Create Employee Folder button first.".replace("  ", " ") or
              m == "The folder path has not been created.  Please use the Create Employee Folder button first.", (t, m))
        sql("UPDATE tblEmployee SET EmployeeFolder = 'X:\\isolated-test\\employee' WHERE EmployeeID = ?", (eid,))
        last_cell().dblclick()
        t, m = msgbox()
        check("Face sheet: folder but no file -> Access message 2", t == "Open Employee Face Sheet Failed" and "has not been populated yet for this employee" in m
              and "Populate Employee Face Sheet button first." in m, (t, m))
        req = urllib.request.Request(f"{BE}/api/sync/documents/employee/{eid}/facesheet?filename=09%20Test%20Person%20Employee%20Face%20Sheet.xlsx", data=BYTES, method="PUT",
                                     headers={"X-Upload-Key": KEY, "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"})
        with urllib.request.urlopen(req) as r:
            up = json.loads(r.read().decode())
        check("Face sheet: the office upload stores the file", up.get("ok") is True and up.get("size") == len(BYTES), up)
        got = []
        pg.on("response", lambda r: got.append((r.url, r.status)) if "employee-face-sheet" in r.url else None)
        try:
            with ctx.expect_page(timeout=15000) as newp:
                last_cell().dblclick()
            opened = newp.value.url.startswith("blob:")
        except Exception as exc:  # noqa: BLE001 - a download instead of a new tab is the browser's choice for .xlsx
            opened = str(exc)[:80]
        pg.wait_for_timeout(800)
        fetched = [u for u, s in got if s == 200 and "check=true" not in u]
        check("Face sheet: the file opens (asked first, then fetched)", bool(fetched) and any("check=true" in u for u, _ in got), (opened, got[-2:]))
        check("Face sheet: no message box when the file opens", pg.locator('[role=alertdialog][aria-label="Microsoft Access"]').count() == 0)
        with urllib.request.urlopen(f"{BE}/api/tracking/employee-face-sheet/{eid}") as r:
            body = r.read()
        check("Face sheet: the bytes served are the uploaded file", body == BYTES, len(body))
        try:
            urllib.request.urlopen(f"{BE}/api/menu/documents/employee/{eid}/facesheet")
            generic = 200
        except urllib.error.HTTPError as e:
            generic = e.code
        check("Face sheet: not reachable through the general document address", generic == 404, generic)
        check("No page errors", not errors, errors[:2])
    finally:
        sql("DELETE FROM tblEmployeeHealthInsurance")
        sql("UPDATE tblEmployee SET EmployeeFolder = ?, MaxWeekEndingDate = ?, HealthInsuranceTurnOffAlarm = ? WHERE EmployeeID = ?", (*keep, eid))
        b.close()

print(f"{sum(RES)}/{len(RES)} passed")
