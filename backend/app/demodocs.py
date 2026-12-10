"""Demo-only: put a few real (tiny, generated) PDFs in the web document store so the demo's
Open W-9 / Open WC / Open GL / Open Contract buttons serve actual files. In production the office
uploads the real documents with tools/office-docs/upload_docs.py."""
from __future__ import annotations


def _pdf(text: str) -> bytes:
    stream = f"BT /F1 18 Tf 72 720 Td ({text}) Tj ET".encode()
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            (b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
             b"/Resources << /Font << /F1 5 0 R >> >> >>"),
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, obj in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 " + str(len(objs) + 1).encode() + b"\n0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += (b"trailer\n<< /Size " + str(len(objs) + 1).encode() + b" /Root 1 0 R >>\nstartxref\n"
            + str(xref).encode() + b"\n%%EOF\n")
    return out


def seed_demo_documents(customers) -> int:
    from . import webstore

    if not customers or webstore.list_documents("customer", customers[0].CustomerID):
        return 0
    made = 0
    for cust in customers:  # every demo customer, so any week's selection has its documents
        for kind, label, col in (("w9", "W-9", "HLinkW9"), ("wc", "WC Certificate", "HLinkWCxDate"),
                                 ("gl", "GL Certificate", "HLinkGLxDate"), ("contract", "Contract", "HLinkSalesContract")):
            webstore.save_document("customer", cust.CustomerID, kind, f"{label} {cust.CustBusName}.pdf",
                                   "application/pdf", _pdf(f"{label} - {cust.CustBusName} - demo document"))
            made += 1
            for sfx in webstore.DOC_SUFFIXES:   # the suffixed links the demo customer has (tblCustomer.HLink<doc><suffix>)
                if getattr(cust, f"{col}{sfx}", None):
                    webstore.save_document("customer", cust.CustomerID, f"{kind}-{sfx}", f"{label} {sfx} {cust.CustBusName}.pdf",
                                           "application/pdf", _pdf(f"{label} ({sfx}) - {cust.CustBusName} - demo document"))
                    made += 1
    return made
