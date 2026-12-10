"use client";

/* The Outlook message Access opens with SendOutlookMessage(..., DisplayMessage:=True) (.Display): the user reviews it, may change
 * To / Cc / Subject / the body, and presses Send - or closes it and nothing is sent. Several messages open at once (one per
 * contact), stacked like Outlook windows. The attachment opens from its chip. */
import { useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { cleanRich } from "./HelpTopics";

export type Draft = { id: string; to: string; cc: string; subject: string; html: string; from: string | null; attachment: string | null; attachments?: string[] };

export default function OutlookMessage({ draft, index, onDone, msg }: {
  draft: Draft; index: number; onDone: (sent: boolean) => void; msg: (t: string, title?: string) => void;
}) {
  const [to, setTo] = useState(draft.to);
  const [cc, setCc] = useState(draft.cc ?? "");
  const [subject, setSubject] = useState(draft.subject);
  const [busy, setBusy] = useState(false);
  const body = useRef<HTMLDivElement>(null);
  const send = async () => {
    setBusy(true);
    try {
      await api.emailDraftSend(draft.id, { to, cc: cc || null, subject, html: body.current?.innerHTML ?? draft.html });
      onDone(true);
    } catch (e) { msg(describeError(e), "Microsoft Outlook"); } finally { setBusy(false); }
  };
  const close = async () => { try { await api.emailDraftClose(draft.id); } catch { /* already gone */ } onDone(false); };
  const files = draft.attachments ?? (draft.attachment ? [draft.attachment] : []);   // the report PDF, then the timesheet files
  const openAttachment = async (i: number) => {
    try { const { blob } = await downloadFile(`/api/tracking/email-drafts/${draft.id}/attachment?index=${i}`); window.open(URL.createObjectURL(blob), "_blank"); }
    catch (e) { msg(describeError(e)); }
  };
  const row = { display: "flex", alignItems: "center", gap: 8, margin: "3px 0" } as const;
  const lbl = { width: 64, textAlign: "right" as const, color: "#444" };
  return (
    <div className="axf-window" role="dialog" aria-label={`${subject || "Untitled"} - Message (HTML)`}
         style={{ position: "fixed", left: 120 + index * 28, top: 70 + index * 28, width: 860, zIndex: 1600 + index, background: "#fff" }}>
      <div className="axf-titlebar"><span>{subject || "Untitled"} - Message (HTML)</span>
        <button type="button" aria-label="Close" className="axf-x" onClick={close}>✕</button></div>
      <div style={{ padding: 10, fontFamily: "Segoe UI, Calibri, sans-serif", fontSize: 13 }}>
        <div style={{ display: "flex", gap: 10 }}>
          <button type="button" className="axs-btn" disabled={busy} onClick={send} style={{ width: 70, height: 58, fontWeight: 600 }} aria-label="Send">Send</button>
          <div style={{ flex: 1 }}>
            <div style={row}><span style={lbl}>From</span><span aria-label="From">{draft.from ?? ""}</span></div>
            <div style={row}><span style={lbl}>To</span><input aria-label="To" value={to} onChange={(e) => setTo(e.target.value)} style={{ flex: 1 }} /></div>
            <div style={row}><span style={lbl}>Cc</span><input aria-label="Cc" value={cc} onChange={(e) => setCc(e.target.value)} style={{ flex: 1 }} /></div>
          </div>
        </div>
        <div style={row}><span style={{ ...lbl, width: 144 }}>Subject</span><input aria-label="Subject" value={subject} onChange={(e) => setSubject(e.target.value)} style={{ flex: 1 }} /></div>
        {files.length > 0 && <div style={{ ...row, flexWrap: "wrap" }}><span style={{ ...lbl, width: 144 }}>Attached</span>
          {files.map((f, i) => <button key={i} type="button" className="axs-btn" onClick={() => void openAttachment(i)}
                                       aria-label={i === 0 ? "Attachment" : `Attachment ${i + 1}`}>📄 {f}</button>)}</div>}
        <div ref={body} contentEditable suppressContentEditableWarning aria-label="Message body" dangerouslySetInnerHTML={{ __html: cleanRich(draft.html) }}
             style={{ border: "1px solid #c8c8c8", minHeight: 260, maxHeight: 420, overflowY: "auto", padding: 8, marginTop: 6, outline: "none" }} />
      </div>
    </div>
  );
}
