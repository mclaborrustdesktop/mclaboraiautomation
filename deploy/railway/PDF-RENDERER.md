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

## Real Railway build verification (2026-12-14) - the image builds and renders; ONE defect was found and fixed

Method: a throwaway Railway service (`pdf-image-check`, demo data, no public domain, no production variables) built the Dockerfile from the repository folder; it was deleted afterwards.
The live backend and frontend were not touched (deployment IDs unchanged: backend edb1adc9..., frontend c17c79d2...).

1. First build FAILED at the Playwright step: `libatomic.so.1: cannot open shared object file` (exit 127) - Playwright's bundled Node driver needs libatomic1, which python:3.12-slim-bookworm does not provide.
   Fix (committed locally, `deploy/railway/backend-pdf.Dockerfile`): `apt-get install libatomic1` before `pip install -r requirements-pdf.txt` / `playwright install --with-deps chromium`.
2. Second build SUCCEEDED, including the build-time print check ("PDF renderer OK" as the non-root app user).
3. Runtime check inside the Railway container (`tools/pdf-check/railway_pdfcheck.py`, the same Dockerfile layers with only the CMD replaced): `pdf.available = True`; one invoice PDF 31,594 bytes, 1 page, 2.6 s (first, cold);
   three invoices 40,809 bytes, 5 pages, 1.1 s; the invoice, schedule and timesheet reports printed to valid PDFs (31,594 / 27,866 / 30,946 bytes). All start with `%PDF-`.
4. Not measured: the final image size, and Chromium's memory on the production plan; the check ran in a demo-data service, not against production data.

The release that would use it is prepared and NOT deployed: set `RAILWAY_DOCKERFILE_PATH=deploy/railway/backend-pdf.Dockerfile` on the production backend service (a configuration change that needs your approval),
redeploy, verify `/api/health` and one invoice PDF via Invoice Search > Save to Single PDF, rollback = remove the variable and redeploy.

## Production preparation (2026-12-14, round 39): measured on a second real Railway build (throwaway service, deleted again)

Built with the fixed Dockerfile; inside the container the app was started with uvicorn using the image's own settings (1 worker, demo data) and real HTTP requests rendered PDFs.

| Measurement | Result |
|---|---|
| App alone, 1 worker, after start | 160 MB resident; cgroup 179 MB; /api/health 200 (the image's HEALTHCHECK call) |
| Cold first PDF (Chromium start) | 14.4 s |
| Warm renders | 1 invoice about 1 s; 5 invoices (9 pages) 2.0 s; 15 invoices (29 pages) 1.3 s |
| 12 sequential renders | 11.9 s (about 1 s each) |
| 3 simultaneous renders | 3.6 s: they queue behind the renderer lock, all succeed |
| Peak memory while rendering | resident set of all processes about 714 MB (this over-counts shared pages); cgroup peak 579 MB |
| Plan sizing | 2 web workers (about 160 MB each) plus one Chromium (about 400 MB) is about 750 - 850 MB at peak; the container needs at least 1 GB, 2 GB is comfortable |

Rendering tests: 1, 5 and 15 invoices as one PDF (valid `%PDF-`, page counts as expected), the invoice / schedule / timesheet reports, concurrent requests.
Not measured: the image size; the plan's actual memory limit (the test container showed the host's 24 GB cgroup, not the plan's).

Rollback compatibility: the PDF image is the live image plus Playwright, Chromium and fonts; it runs the same application code and the same start command, and touches no data or schema. Without the Chromium layers the same code answers 503 "PDF output is not available on this server" (View and Print keep working), so switching back and forth is safe in both directions.

Release steps (need your approval): (1) set `RAILWAY_DOCKERFILE_PATH=deploy/railway/backend-pdf.Dockerfile` on the production backend; (2) redeploy; (3) check `/api/health` and one Save-to-PDF in Invoice Search; (4) watch memory for one day.
Rollback: remove the variable and redeploy.
