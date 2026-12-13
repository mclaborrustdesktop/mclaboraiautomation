"""Static + unit check that the six display / request fixes of commit 47fb5e1 (and the refresh-label fix after it) are still in the code.
Run from the repository root with the project Python:  python tools/this-week-tests/verify_six_fixes.py"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
read = lambda rel: (ROOT / rel).read_text(encoding="utf-8")  # noqa: E731
checks = []


def check(name, ok):
    checks.append((name, bool(ok)))
    print(("PASS  " if ok else "FAIL  ") + name)


from types import SimpleNamespace  # noqa: E402

from app.config import Settings  # noqa: E402

nm = lambda s: Settings.sync_source_name.fget(SimpleNamespace(sync_source_label=s))  # noqa: E731
check("1 source label: a dated bracketed remark is dropped", nm("the office McLabor database (snapshot of November 13, 2026; not yet refreshed from the live server)") == "the office McLabor database")
check("1 banner / 423 / status use the undated name", "sync_source_label" not in read("backend/app/syncmirror.py") and "{settings.sync_source_label}" not in read("backend/app/main.py"))
check("1b 'refreshed twice a day' is gone from the banner and the footer", "twice a day" not in read("frontend/src/components/SyncBanner.tsx") + read("frontend/src/components/AppShell.tsx"))
tr = read("backend/app/routers/tracking.py")
check("2 missing-file message is the Access wording only", "tools/office-docs" not in tr.split("def customer_document")[1][:3000] if "def customer_document" in tr else "tools/office-docs.)" not in tr)
check("2 menu document route has no developer path", "tools/office-docs" not in read("backend/app/routers/menu.py"))
check("3 System status reports the approved schema", "approved_tables" in read("backend/app/routers/system.py") and "approved_tables" in read("frontend/src/app/system/page.tsx"))
check("3 the real-data mirror is not described as read-write", "PostgreSQL mirror, read-only" in read("backend/app/production.py"))
check("4 'demo database' only when demo", "demo ? " in read("frontend/src/app/employees/page.tsx"))
check("5 rich-text notes go through richToText", read("frontend/src/app/tracking/week/page.tsx").count("richToText(info?.") == 2)
check("6 no semus-reset write on a search-only site", re.search(r'customerId === "" \|\| searchOnly\) \{ load', read("frontend/src/app/tracking/week/page.tsx")) is not None)
failed = [n for n, ok in checks if not ok]
print(f"{len(checks) - len(failed)}/{len(checks)} passed")
sys.exit(1 if failed else 0)
