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
