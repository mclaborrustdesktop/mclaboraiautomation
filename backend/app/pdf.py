"""Report PDFs - the website's DoCmd.OutputTo acOutputReport, acFormatPDF.

The report engine (access_reports.render) already lays each report out as Access pages: Letter, 0.25" margins,
one absolutely positioned .page per sheet, @page { size: letter; margin: 0 }. Chromium's print-to-PDF prints that
HTML exactly as the browser shows it, so the PDF has the same pages, page breaks and [Page] / [Pages] numbers as
the on-screen report.

The renderer is headless Chromium through Playwright. It is a local-preview dependency today: the production image
does not include Chromium (see the This Week parity report - adding it is a deploy decision). available() says
whether PDFs can be produced; callers that must send a PDF refuse to send without one rather than fall back to HTML."""
from __future__ import annotations

import threading

_LOCK = threading.Lock()
MISSING = ("PDF output is not available on this server: install the Chromium renderer "
           "(pip install playwright; python -m playwright install chromium).")


_AVAILABLE: bool | None = None


def available() -> bool:
    """Playwright is installed AND its Chromium build is on disk (checked once per process)."""
    global _AVAILABLE
    if _AVAILABLE is None:
        try:
            import os

            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                _AVAILABLE = os.path.exists(p.chromium.executable_path)
        except Exception:  # noqa: BLE001
            _AVAILABLE = False
    return _AVAILABLE


def html_to_pdf(html: str) -> bytes:
    """Prints a rendered report page set to PDF (Letter, no extra margins - the pages carry their own)."""
    from playwright.sync_api import sync_playwright

    with _LOCK, sync_playwright() as p:
        browser = p.chromium.launch(args=["--disable-dev-shm-usage"])   # containers have a small /dev/shm
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.emulate_media(media="print")
            return page.pdf(format="Letter", print_background=True, prefer_css_page_size=True,
                            margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        finally:
            browser.close()


def attachment(filename_stem: str, html: str) -> tuple[str, bytes, str, str]:
    """(filename, data, maintype, subtype) for mailer.send: '<stem>.PDF', as Access names its OutputTo files."""
    return (f"{filename_stem}.PDF", html_to_pdf(html), "application", "pdf")
