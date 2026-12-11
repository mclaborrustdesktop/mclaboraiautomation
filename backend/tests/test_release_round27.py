"""Round 27 (release preparation): how stored office documents leave the website. Passive types only, no type sniffing,
a clean file name, never anonymous; and the production switches for the sensitive functions stay closed by default."""
from __future__ import annotations

from types import SimpleNamespace

from sqlalchemy import delete

from app import webstore, wccreport
from app.config import settings

UP = {"X-Upload-Key": "u" * 48}
CID = 987650001   # an id no seeded customer uses


def _clean():
    with webstore._session() as s:
        s.execute(delete(webstore.WebDocument).where(webstore.WebDocument.entity_id == CID))
        s.commit()


def test_stored_documents_are_served_as_passive_files(client, admin_headers, monkeypatch):
    monkeypatch.setattr(settings, "sync_api_key", "s" * 48)
    monkeypatch.setattr(settings, "upload_api_key", "u" * 48)
    try:
        pdf = b"%PDF-1.4 isolated test"
        assert client.put(f"/api/sync/documents/customer/{CID}/contract?filename=Sales%20Contract.pdf", content=pdf,
                          headers={**UP, "Content-Type": "application/pdf"}).status_code == 200
        r = client.get(f"/api/menu/documents/customer/{CID}/contract", headers=admin_headers)
        assert r.status_code == 200 and r.content == pdf and r.headers["content-type"].startswith("application/pdf")
        assert r.headers["content-disposition"].startswith('inline; filename="Sales Contract.pdf"')
        assert r.headers["x-content-type-options"] == "nosniff" and "sandbox" in r.headers["content-security-policy"]
        assert "no-store" in r.headers["cache-control"]
        # a page saved as a document must never be opened as a page of the website
        html = b"<html><script>alert(1)</script></html>"
        assert client.put(f"/api/sync/documents/customer/{CID}/w9?filename=w9.htm", content=html,
                          headers={**UP, "Content-Type": "text/html"}).status_code == 200
        r = client.get(f"/api/menu/documents/customer/{CID}/w9", headers=admin_headers)
        assert r.content == html and r.headers["content-type"].startswith("application/octet-stream")
        assert r.headers["content-disposition"].startswith("attachment;")
        # the file name cannot break out of its header
        assert client.put(f"/api/sync/documents/customer/{CID}/gl?filename=a%22b%0d%0aX-Evil%3A1%2Fc%C3%A9.pdf", content=pdf,
                          headers={**UP, "Content-Type": "application/pdf"}).status_code == 200
        r = client.get(f"/api/menu/documents/customer/{CID}/gl", headers=admin_headers)
        assert "x-evil" not in r.headers and r.headers["content-disposition"].startswith('inline; filename="abX-Evil:1c_.pdf"')
        # never without a sign-in, never without the upload key
        assert client.get(f"/api/menu/documents/customer/{CID}/contract").status_code in (401, 403)
        assert client.get(f"/api/menu/documents/customer/{CID}").status_code in (401, 403)
        assert client.put(f"/api/sync/documents/customer/{CID}/wc?filename=x.pdf", content=pdf).status_code in (401, 403)
    finally:
        _clean()


def test_sensitive_functions_are_closed_on_a_shared_password_site():
    allowed = type(settings).face_sheets_allowed.fget
    real = lambda **k: SimpleNamespace(**{"is_real_data": True, "face_sheet_enabled": False, "access_mode": "passcode", **k})  # noqa: E731
    assert allowed(real()) is False
    assert allowed(real(face_sheet_enabled=True)) is False                 # the switch alone does not open them behind the shared password
    assert allowed(real(face_sheet_enabled=True, access_mode="")) is False
    assert settings.face_sheet_enabled is False
    # the WCC report needs every one of its fields; the isolated demo has them, real data does not map them
    assert set(wccreport.NEEDS) and wccreport.available() is True
