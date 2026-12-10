"""Start the backend on :8000 for automated tests, on a FRESH demo tracking database and a FRESH web store.

    backend\\.venv\\Scripts\\python.exe tools\\this-week-tests\\start_isolated_backend.py

Picks the first unused N and uses backend/mclabor_testrun_N.db + backend/web_auth_testrun_N.db (demo seed on start).
Existing files are never reused, overwritten or deleted. Refuses to start when :8000 is already taken.
The localhost:3000 frontend proxies to :8000, so the browser suites then run against these isolated files.
"""
import os
import socket
import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[2] / "backend"


def main() -> None:
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", 8000)) == 0:
            sys.exit("Port 8000 is in use (another backend is running). Stop it first; nothing was started.")
    n = 1
    while (BACKEND / f"mclabor_testrun_{n}.db").exists() or (BACKEND / f"web_auth_testrun_{n}.db").exists():
        n += 1
    env = dict(os.environ, DATA_SOURCE="demo", ACCESS_MODE="open", SEED_ON_STARTUP="true",
               DATABASE_URL=f"sqlite:///./mclabor_testrun_{n}.db", WEB_AUTH_DATABASE_URL=f"sqlite:///./web_auth_testrun_{n}.db",
               CORS_ORIGINS="http://localhost:3000,http://127.0.0.1:3000")
    print(f"Isolated backend: mclabor_testrun_{n}.db + web_auth_testrun_{n}.db (Ctrl+C to stop)", flush=True)
    py = BACKEND / ".venv" / "Scripts" / "python.exe"
    subprocess.run([str(py if py.exists() else sys.executable), "-m", "uvicorn", "app.main:app", "--port", "8000"], cwd=BACKEND, env=env, check=False)


if __name__ == "__main__":
    main()
