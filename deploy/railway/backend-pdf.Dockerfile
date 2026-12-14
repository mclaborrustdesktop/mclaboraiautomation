# PROPOSED - NOT IN USE. The MC Labor backend image for Railway WITH the PDF renderer (headless Chromium through
# Playwright), so report e-mails attach real PDFs like Access's DoCmd.OutputTo acFormatPDF (backend/app/pdf.py).
# Identical to backend.Dockerfile except the two marked PDF blocks. Railway keeps building backend.Dockerfile until
# backend.railway.json's "dockerfilePath" is pointed here - that switch is a deploy decision for Ray, not made yet.
# See deploy/railway/PDF-RENDERER.md for sizes, memory and the verification steps.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    LOG_FORMAT=json ACCESS_LOG=true \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

RUN apt-get update && apt-get install -y --no-install-recommends curl gnupg2 ca-certificates apt-transport-https \
    && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
    && echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" > /etc/apt/sources.list.d/mssql-release.list \
    && apt-get update && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
    && apt-get purge -y curl gnupg2 && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt backend/requirements-pdf.txt ./
RUN pip install -r requirements.txt

# --- PDF block 1: Playwright and its Chromium build with the system libraries Chromium needs (fonts included),
#     installed as root into /ms-playwright so the non-root app user can run it read-only.
# libatomic1: Playwright's bundled Node driver needs it and python:3.12-slim does not ship it (found by the first real Railway build, 2026-12-14:
# "libatomic.so.1: cannot open shared object file", exit 127). Installed first so `playwright install --with-deps` can run at all.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/* \
    && pip install -r requirements-pdf.txt \
    && python -m playwright install --with-deps chromium \
    && apt-get install -y --no-install-recommends fonts-liberation fonts-crosextra-carlito \
    && rm -rf /var/lib/apt/lists/* \
    && chmod -R a+rX /ms-playwright

COPY backend/app ./app
COPY docs/schema ./docs/schema
COPY tools/prod-check/required_schema.json ./tools/prod-check/required_schema.json
RUN useradd --create-home --uid 10001 app && chown -R app:app /app
USER app
ENV SCHEMA_CSV_DIR=/app/docs/schema REQUIRED_SCHEMA_JSON=/app/tools/prod-check/required_schema.json

# --- PDF block 2: fail the build if Chromium cannot print a page as the app user (the same call app/pdf.py makes).
RUN python -c "from playwright.sync_api import sync_playwright as s; p=s().start(); b=p.chromium.launch(args=['--disable-dev-shm-usage']); pg=b.new_page(); pg.set_content('<p>ok</p>'); assert pg.pdf(format='Letter')[:5]==b'%PDF-'; b.close(); p.stop(); print('PDF renderer OK')"

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request,sys; sys.exit(0 if urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health', timeout=4).status == 200 else 1)"

CMD ["sh", "-c", "python -m uvicorn app.main:app --host :: --port ${PORT:-8000} --workers ${WEB_WORKERS:-2} --no-access-log"]
