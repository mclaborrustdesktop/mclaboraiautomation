# PDF renderer for report e-mails (prepared, not deployed)

Access attaches its reports as PDFs (`DoCmd.OutputTo acOutputReport, …, acFormatPDF`). The website prints the same
Access-layout report HTML to PDF with headless Chromium through Playwright (`backend/app/pdf.py`). Without the renderer
the server refuses to send those e-mails ("PDF output is not available on this server…") rather than falling back to HTML.

## What is prepared

| File | Purpose |
|---|---|
| `deploy/railway/backend-pdf.Dockerfile` | The Railway image plus Playwright, its Chromium build and the libraries/fonts Chromium needs. A build step prints one page as the non-root app user, so a broken renderer fails the build instead of a send. |
| `backend/requirements-pdf.txt` | `playwright==1.65.2`, the version the local preview and tests use. |
| `tools/pdf-check/verify_pdf_renderer.py` | Prints every This Week report to PDF and checks the PDF page count against the report's own pages. |

Railway still builds `deploy/railway/backend.Dockerfile`. Nothing switches until `backend.railway.json` points
`dockerfilePath` at `backend-pdf.Dockerfile` (and its watch patterns include it). That is a deploy decision.

## Local verification (2026-12-08)

All seven report layouts printed with matching page counts, 0.75-1.0 s per report, 39-47 KB per PDF:
rptInvoice, rptManpowerSchedule, rptManpowerScheduleBlast, rptTimesheet, rptVerifyWorkHours,
rptVerifyWorkHours_VerifySent, rptJobAppProblemsMLS (3 pages).

## Railway considerations

- **Image size:** Chromium and its libraries add roughly 300-400 MB to the image.
- **Memory:** one headless Chromium uses roughly 150-250 MB while printing. `pdf.py` prints one report at a time per worker
  (a lock) and closes the browser after each PDF; with `WEB_WORKERS=2` plan for about 500 MB headroom during sends.
- **Shared memory:** containers have a small `/dev/shm`; `pdf.py` launches Chromium with `--disable-dev-shm-usage`.
- **Sandbox:** Playwright launches Chromium without the setuid sandbox by default, which is what non-root containers need.
- **Not verified here:** this PC has no Docker, so the image itself has not been built. The first step after approval is a
  Railway build of `backend-pdf.Dockerfile` on a non-production service; its build-time print check confirms the renderer.

## Verification status (2026-12-13) - NOT built, NOT deployed

Verified on this PC without Docker (an image build needs Docker or a Railway build, neither done):

| Check | Result |
|---|---|
| backend-pdf.Dockerfile differs from the live backend.Dockerfile only by the Playwright browsers path, `requirements-pdf.txt` and its pip / `playwright install --with-deps chromium` / fonts block, and the build-time print check | confirmed by diff; same base image (python:3.12-slim-bookworm), same CMD, same non-root user |
| every COPY source exists and is not excluded by .dockerignore | yes (backend/requirements.txt, backend/requirements-pdf.txt, backend/app, docs/schema, tools/prod-check/required_schema.json) |
| `pip install --dry-run -r backend/requirements-pdf.txt` | resolves (playwright==1.65.2) |
| Playwright 1.65.2 supports Debian 12 (bookworm, x64) for Chromium | yes: its registry has a debian12-x64 entry for Chrome for Testing linux64 |
| the Dockerfile's own build check (launch Chromium, print a page to PDF, assert "%PDF-") | passes locally with the same Playwright version |
| the seven This Week report layouts print to PDF with matching page counts (tools/pdf-check/verify_pdf_renderer.py) | yes, 2026-12-12 |

NOT verified: that `apt-get install` / `playwright install --with-deps` succeed inside the Railway build, the final image size, and the memory use of Chromium on the service.

How the production build would pick it up. Railway reads the Dockerfile path from the SERVICE SETTING (Settings > Build > Dockerfile Path) or the variable
`RAILWAY_DOCKERFILE_PATH`; `deploy/railway/backend.railway.json` is not what selects it. The live backend sets no such variable today (only WEB_WORKERS=2 among
build-related names), so it uses the path saved in the service settings, `deploy/railway/backend.Dockerfile`.

Steps after Ray approves (each is a production configuration change, none was made):
1. Build first on a non-production service or a copy of the service: set `RAILWAY_DOCKERFILE_PATH=deploy/railway/backend-pdf.Dockerfile`; the build fails if the print check fails.
2. On success, set the same on the production backend service and redeploy; check `/api/health` and run a report print.
3. Rollback: remove the variable (or set it back to `deploy/railway/backend.Dockerfile`) and redeploy; no data is touched.
Watch: image +300-400 MB; about 250 MB extra memory while a report prints (WEB_WORKERS=2: plan 500 MB).
