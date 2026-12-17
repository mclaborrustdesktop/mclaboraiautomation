"""Round 59: response time and size of the heaviest routes for the shared-password session (real-data mirror).   python r59_timing.py <backend url> <key dir>"""
import sys, time
from pathlib import Path
import httpx
BASE, KEY = sys.argv[1], Path(sys.argv[2])
c = httpx.Client(base_url=BASE, timeout=300)
pw = (KEY / "settings.txt").read_text(encoding="utf-8").split()[0]
H = {"Authorization": "Bearer " + c.post("/api/auth/unlock", json={"password": pw}, headers={"X-Forwarded-For": "198.51.100.201"}).json()["access_token"]}
wk = c.get("/api/tracking/weeks", headers=H).json()["weeks"][1]
for label, url in [("edit-screen (This Week)", f"/api/tracking/edit-screen?week={wk}"), ("dashboard", "/api/dashboard"), ("employees list", "/api/employees?page=1&page_size=50"),
                   ("employees search-screen", "/api/employees/search-screen?limit=500"), ("customers list", "/api/customers?page=1&page_size=50"), ("quick search", "/api/tracking/empl-quick-search"),
                   ("sick hours", "/api/tracking/sick-hours?year=*"), ("job app problems", "/api/tracking/assigned-search?mode=job_app"), ("mls report", "/api/tracking/assigned-search/mls-report"),
                   ("deleted report", f"/api/tracking/assigned-search/deleted-report?week={wk}"), ("yearly revenue", "/api/tracking/yearly-revenue"), ("edit salesman report", "/api/tracking/edit-salesman-report"),
                   ("onsite", f"/api/tracking/onsite-search?start={wk}&end={wk}"), ("email addresses", f"/api/tracking/assigned-search/mode?mode=Email%20Addresses&week={wk}")]:
    t = time.time()
    try:
        r = c.get(url, headers=H)
        print(f"{label:26} {r.status_code}  {time.time() - t:6.1f} s  {len(r.content) / 1e6:6.2f} MB", flush=True)
    except Exception as e:
        print(f"{label:26} ERR {type(e).__name__} after {time.time() - t:.0f} s", flush=True)
