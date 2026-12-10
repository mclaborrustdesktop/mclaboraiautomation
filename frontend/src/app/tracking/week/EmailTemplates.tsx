"use client";

/* frmEmailTemplates ("Email/Text/Letter/Postcard Templates", This Week S Admin cmdEmailTemplates) with frmEmailTemplatesList,
 * frmQueryFieldNames and frmEmailTemplatesPreview, from their VBA: the Type / Send Type / name filters, Up / Down / Delete over the
 * selected list rows, New / Copy / Rename (InputBox + duplicate check), Save (Valid, PlainText for Text), Cancel, the send-type
 * enabling (EnableControls), the Body / Newsletter conflict, Insert of a query field / [Signature] / [Logo] / [Employee Bio] /
 * a company address at the caret, Get / Remove Signature and Logo (the office picture files, uploaded), Save/Preview.
 * Build opens the newsletter editor, which needs the office newsletter HTML files (not on the website). */
import { useCallback, useEffect, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";
import { openHelp } from "./axHelp";
import { cleanRich } from "./HelpTopics";

const FORM = FORMS.frmEmailTemplates;
const PREVIEW = FORMS.frmEmailTemplatesPreview;
const TYPES = ["Accident", "Customer", "Employee", "Newsletter"];
type T = Awaited<ReturnType<typeof api.emailTemplate>>["template"] & object;
type Row = Awaited<ReturnType<typeof api.emailTemplates>>["rows"][number];
type Ask = (a: { title: string; text: string; onYes: () => void; onNo?: () => void }) => void;
type Msg = (t: string, title?: string) => void;

const empty = (): Partial<T> => ({ EmailTemplateViewEmail: false });
const sendTypesFor = (type: string | null | undefined) =>
  type === "Customer" || type === "Employee" ? ["Email", "Text", "Letter", "Postcard"] : type === "Newsletter" ? ["Email"] : ["Email", "Text"];

function InputBox({ title, prompt, onOk, onCancel }: { title: string; prompt: string; onOk: (v: string) => void; onCancel: () => void }) {
  const [v, setV] = useState("");
  return (
    <div className="axs-overlay" style={{ zIndex: 1950 }}>
      <div className="axs-dialog" role="dialog" aria-label={title}>
        <div className="axs-dialogtitle">{title}</div>
        <div style={{ display: "flex", gap: 12, padding: 12 }}>
          <div style={{ flex: 1 }}>{prompt}</div>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            <button type="button" className="axs-btn" onClick={() => onOk(v)}>OK</button>
            <button type="button" className="axs-btn" onClick={onCancel}>Cancel</button>
          </div>
        </div>
        <input aria-label="InputBox" autoFocus value={v} onChange={(e) => setV(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") onOk(v); }}
               style={{ margin: "0 12px 12px", width: "calc(100% - 24px)" }} />
      </div>
    </div>
  );
}

function Img({ path }: { path: string | null | undefined }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => {
    setSrc(null);
    if (!path?.startsWith("web:")) return;
    let url = "";
    void downloadFile(`/api/tracking/email-templates/images/${path.slice(4)}`).then(({ blob }) => { url = URL.createObjectURL(blob); setSrc(url); }).catch(() => {});
    return () => { if (url) URL.revokeObjectURL(url); };
  }, [path]);
  if (!path) return null;
  if (src) return <img src={src} alt="" style={{ width: "100%", height: "100%", objectFit: "contain" }} />;
  // an office path that is not uploaded yet: the stored path text
  return <div style={{ fontSize: 10, color: "#666", padding: 2, wordBreak: "break-all" }}>{path.startsWith("web:") ? "" : path}</div>;
}

export default function EmailTemplates({ onClose, msg, ask }: { onClose: () => void; msg: Msg; ask: Ask }) {
  const [typeF, setTypeF] = useState("");
  const [sendF, setSendF] = useState("");
  const [search, setSearch] = useState("");
  const [rows, setRows] = useState<Row[]>([]);
  const [reports, setReports] = useState<{ id: number; name: string | null; form: string | null }[]>([]);
  const [queries, setQueries] = useState<string[]>([]);
  const [sel, setSel] = useState<{ top: number; height: number }>({ top: 0, height: 0 });   // 1-based
  const [t, setT] = useState<Partial<T>>(empty());
  const [fields, setFields] = useState<string[]>([]);
  const [field, setField] = useState<string | null>(null);   // the yellow (Selected) Query Field Name
  const [addrs, setAddrs] = useState<{ name: string; address: string | null; modified: string | null }[]>([]);
  const [addr, setAddr] = useState("");
  const [copyFrom, setCopyFrom] = useState<number | null>(null);   // varCopyEmailTemplateID
  const [input, setInput] = useState<{ title: string; prompt: string; onOk: (v: string) => void } | null>(null);
  const [preview, setPreview] = useState<Awaited<ReturnType<typeof api.emailTemplatePreview>> | null>(null);
  const body = useRef<HTMLDivElement>(null);
  const bodyRange = useRef<Range | null>(null);
  const subj = useRef<HTMLInputElement>(null);
  const subjSel = useRef<{ start: number; end: number }>({ start: 0, end: 0 });
  const fileKind = useRef<"Signature" | "Logo">("Signature");
  const fileInput = useRef<HTMLInputElement>(null);

  const reload = useCallback(async (tf = typeF, sf = sendF, s = search) => {
    try {
      const r = await api.emailTemplates(tf, sf, s);
      setRows(r.rows); setReports(r.reports); setQueries(r.queries);
      return r.rows;
    } catch (e) { msg(describeError(e)); return []; }
  }, [typeF, sendF, search, msg]);
  useEffect(() => {   // Form_Load
    void reload("", "", "");
    api.emailTemplateAddresses().then(setAddrs).catch(() => {});
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const set = (p: Partial<T>) => setT((x) => ({ ...x, ...p }));
  const st = t.EmailTemplateSendType ?? null;
  const news = t.EmailTemplateReportID != null;
  // EnableControls: Letter / Postcard / Text / Email (+ Newsletter)
  const en = {
    addresses: st !== "Letter" && st !== "Postcard",
    subject: st !== "Letter" && st !== "Postcard" && st !== "Text",
    body: !(st !== "Letter" && st !== "Postcard" && st !== "Text" && news),
    bio: st === "Letter" || st === "Text" || (st !== "Postcard" && !news),
    pictures: st !== "Letter" && st !== "Postcard" && st !== "Text" && !news,
    report: st !== "Letter" && st !== "Postcard" && st !== "Text",
  };
  const bodyHtml = () => (body.current ? cleanRich(body.current.innerHTML) : (t.EmailTemplateBody ?? ""));
  const enableControls = (sendType: string | null, reportId: number | null | undefined, cur: Partial<T>): Partial<T> => {   // EnableControls(True)
    if (sendType === "Letter" || sendType === "Postcard" || sendType === "Text") {
      setAddr("");
      return { ...cur, EmailTemplateSubject: sendType === "Text" ? null : null, EmailTemplateSignaturePath: null, EmailTemplateLogoPath: null, EmailTemplateReportID: null };
    }
    if (reportId != null) { setAddr(""); if (body.current) body.current.innerHTML = ""; return { ...cur, EmailTemplateBody: null, EmailTemplateSignaturePath: null, EmailTemplateLogoPath: null }; }
    return cur;
  };

  const retrieve = async (id: number | null | undefined) => {   // EmailTemplateRetrieve
    if (!id) { msg("Nothing to retrieve.", "Retrieve Failed"); return; }
    try {
      const r = await api.emailTemplate(id);
      if (!r.ok || !r.template) { msg(r.message ?? "", r.title); return; }
      setT(r.template); setFields(r.fields ?? []); setField(null); setAddr(""); setCopyFrom(null);
      if (body.current) body.current.innerHTML = cleanRich(r.template.EmailTemplateBody ?? "");
    } catch (e) { msg(describeError(e)); }
  };
  const pickType = async (v: string) => {   // cboEmailTemplateType_AfterUpdate
    if (!v) { set({ EmailTemplateType: null }); return; }
    const { sort } = await api.emailTemplateNextSort(v);
    setT((x) => enableControls("Email", x.EmailTemplateReportID, { ...x, EmailTemplateType: v, EmailTemplateSort: sort, EmailTemplateSendType: "Email" }));
  };
  const pickSendType = (v: string) => { if (!v) return; setT((x) => enableControls(v, x.EmailTemplateReportID, { ...x, EmailTemplateSendType: v })); };
  const pickQuery = async (v: string) => {   // FillQueryFieldNames
    set({ EmailTemplateQuery: v || null }); setField(null);
    setFields(v ? await api.emailTemplateQueryFields(v) : []);
  };
  const pickReport = (v: string) => {   // cboEmailTemplateReportID_BeforeUpdate / AfterUpdate
    const id = v ? Number(v) : null;
    if (id != null && bodyHtml().replace(/<[^>]+>|&nbsp;|\s/g, "") !== "") {
      msg("You cannot have both a Body and a Newsletter selection.  Please remove the Body text before building a newsletter.", "Conflict between Body and Newsletter");
      return;
    }
    const apply = () => setT((x) => enableControls(x.EmailTemplateSendType ?? null, id, { ...x, EmailTemplateReportID: id }));
    if (id == null && t.EmailTemplateReportID != null) {
      ask({ title: "Delete Newsletter Information?", text: "Removing the Newsletter selection altogether will also delete any newsletter information that was entered for this template.\n\nContinue with the change to Newsletter?", onYes: apply });
      return;
    }
    apply();
  };

  const save = async (): Promise<Partial<T> | null> => {   // EmailTemplateSave(True)
    const b = { ...t, EmailTemplateBody: en.body ? (bodyHtml() || null) : t.EmailTemplateBody, copy_from_id: copyFrom };
    try {
      const r = await api.emailTemplateSave(b);
      if (!r.ok || !r.template) { msg(r.message ?? "", r.title); return null; }
      setT(r.template); setCopyFrom(null);
      if (body.current && r.template.EmailTemplateSendType === "Text") body.current.innerText = r.template.EmailTemplateBody ?? "";
      const tf = r.template.EmailTemplateType ?? "", sf = r.template.EmailTemplateSendType ?? "";
      setTypeF(tf); setSendF(sf);
      const list = await reload(tf, sf, search);
      const i = list.findIndex((x) => x.EmailTemplate === r.template!.EmailTemplate);   // FindFirst
      setSel(i >= 0 ? { top: i + 1, height: 1 } : { top: 0, height: 0 });
      return r.template;
    } catch (e) { msg(describeError(e)); return null; }
  };
  const nameDialog = (title: string, prompt: string, failTitle: string, then: (name: string) => void) =>
    setInput({ title, prompt, onOk: async (name) => {
      setInput(null);
      if (!name) return;
      if ((await api.emailTemplateNameCheck(name)).exists) {
        msg(`There is already a Template with the name of ${name}.  Please try again with a different name.`, failTitle); return;
      }
      then(name);
    } });
  const doNew = () => nameDialog("New Template", "Enter name of new Template:", "New Failed - Duplicate Name", (name) => {
    // the signature / logo paths are not cleared (as in Access)
    setT((x) => ({ EmailTemplate: name, EmailTemplateViewEmail: false, EmailTemplateSignaturePath: x.EmailTemplateSignaturePath, EmailTemplateLogoPath: x.EmailTemplateLogoPath }));
    setFields([]); setAddr(""); if (body.current) body.current.innerHTML = "";
  });
  const doCopy = () => {
    if (!t.EmailTemplate) { msg("Nothing to copy.", "Copy Failed"); return; }
    nameDialog("Copy Template", "Enter name of new Template:", "Copy Failed - Duplicate Name", async (name) => {
      if (t.EmailTemplateReportID != null) setCopyFrom(t.EmailTemplateID ?? null);
      const { sort } = t.EmailTemplateType ? await api.emailTemplateNextSort(t.EmailTemplateType) : { sort: null };
      const next = enableControls("Email", t.EmailTemplateReportID, { ...t, EmailTemplate: name, EmailTemplateID: undefined, EmailTemplateSort: sort, EmailTemplateSendType: "Email" });
      setT(next);
      const r = await api.emailTemplateSave({ ...next, EmailTemplateBody: bodyHtml() || null, copy_from_id: t.EmailTemplateReportID != null ? t.EmailTemplateID : null });
      if (!r.ok || !r.template) { msg(r.message ?? "", r.title); return; }
      setT(r.template); setCopyFrom(null);
      setTypeF(r.template.EmailTemplateType ?? ""); setSendF(r.template.EmailTemplateSendType ?? "");
      void reload(r.template.EmailTemplateType ?? "", r.template.EmailTemplateSendType ?? "", search);
    });
  };
  const doRename = () => { if (!t.EmailTemplate) return; nameDialog("Rename Template", "Enter new name for Template:", "Rename Failed - Duplicate Name", (name) => set({ EmailTemplate: name })); };

  const listSel = () => ({ type: typeF, send_type: sendF || null, search: search || null, sel_top: Math.max(sel.top, 1), sel_height: sel.top ? sel.height : 0 });
  const move = async (dir: "up" | "down") => {
    if (!rows.length) return;
    const r = await api.emailTemplateMove(dir, listSel());
    if (!r.ok) { if (r.message) msg(r.message, r.title); return; }
    await reload(); setSel({ top: r.sel_top ?? 0, height: sel.height });
  };
  const del = () => {
    if (!rows.length) return;
    if (!sel.top || !sel.height) { msg("Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to delete.", "Delete"); return; }
    ask({ title: "Delete?", text: "Are you sure that you want to delete the selected records?", onYes: async () => {
      try {
        const r = await api.emailTemplateDelete(listSel());
        for (const b of r.blocked ?? []) msg(b, "CANNOT Delete");
        await reload(); setSel({ top: 0, height: 0 });
        setT((x) => ({ ...empty(), EmailTemplateID: x.EmailTemplateID, EmailTemplateReportID: x.EmailTemplateReportID, EmailTemplateSignaturePath: x.EmailTemplateSignaturePath, EmailTemplateLogoPath: x.EmailTemplateLogoPath }));
        setFields([]); if (body.current) body.current.innerHTML = "";
      } catch (e) { msg(describeError(e)); }
    } });
  };

  // InsertAtCursor: the text replaces the selection or goes in at the caret (literal text, no SendKeys syntax)
  const insertBody = (text: string) => {
    const el = body.current;
    if (!el || !en.body) return;
    el.focus();
    const r = bodyRange.current && el.contains(bodyRange.current.startContainer) ? bodyRange.current : null;
    const range = r ?? (() => { const x = document.createRange(); x.selectNodeContents(el); x.collapse(false); return x; })();
    range.deleteContents();
    const lines = text.split(/\r?\n/);
    const frag = document.createDocumentFragment();
    lines.forEach((l, i) => { if (i) frag.appendChild(document.createElement("br")); frag.appendChild(document.createTextNode(l)); });
    const last = frag.lastChild;
    range.insertNode(frag);
    if (last) { range.setStartAfter(last); range.collapse(true); }
    const s = window.getSelection(); s?.removeAllRanges(); s?.addRange(range);
    bodyRange.current = range.cloneRange();
  };
  const insertSubject = (text: string) => {
    if (!en.subject) return;
    const v = t.EmailTemplateSubject ?? "";
    const { start, end } = subjSel.current;
    set({ EmailTemplateSubject: v.slice(0, start) + text + v.slice(end) });
    subjSel.current = { start: start + text.length, end: start + text.length };
  };
  const insertField = (into: "subject" | "body") => {   // InsertQueryText
    if (!field) { msg("Please select a Query Field Name before using Insert.", "Insert"); return; }
    if (into === "subject") insertSubject(`[${field}]`); else insertBody(`[${field}]`);
  };
  const browse = (kind: "Signature" | "Logo") => { fileKind.current = kind; fileInput.current?.click(); };   // ImageBrowse
  const onFile = async (f: File | undefined) => {
    if (!f) return;
    const data = await new Promise<string>((res, rej) => { const rd = new FileReader(); rd.onload = () => res(String(rd.result).split(",")[1] ?? ""); rd.onerror = rej; rd.readAsDataURL(f); });
    try {
      const r = await api.emailTemplateImage(fileKind.current, f.name, data);
      set(fileKind.current === "Signature" ? { EmailTemplateSignaturePath: r.path } : { EmailTemplateLogoPath: r.path });
    } catch (e) { msg(describeError(e)); }
  };
  const doPreview = async () => {   // cmdPreview_Click: Save, then frmEmailTemplatesPreview
    const saved = await save();
    if (!saved?.EmailTemplateID) return;
    try {
      const p = await api.emailTemplatePreview(saved.EmailTemplateID);
      setPreview(p);
      if (p.message) msg(p.message, p.msg_title);
    } catch (e) { msg(describeError(e)); }
  };
  const build = async () => {   // cmdBuild_Click
    if (t.EmailTemplateReportID == null) return;
    if (!(await save())) return;
    const rep = reports.find((r) => r.id === t.EmailTemplateReportID);
    msg(`The newsletter screen (${rep?.form ?? "frmEmailTemplateReport01"}) fills the office newsletter HTML file named in tblEmailTemplateReports ` +
      "from the office folder 00 Templates\\Email Template Report HTML, with its images; those office files are not on the website yet.", "Build");
  };

  const selectRow = (i: number, shift: boolean) => setSel((s) => {
    if (shift && s.top) { const a = Math.min(s.top, i), b = Math.max(s.top + s.height - 1, i); return { top: a, height: b - a + 1 }; }
    return { top: i, height: 1 };
  });
  const list = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrEmailTemplatesList">
      <table className="axf-dstable" style={{ fontFamily: "Calibri, sans-serif", fontSize: 14.6 }}>
        <thead><tr><th className="axf-sel" /><th style={{ width: 112 }}>Email Type</th><th style={{ width: 92 }}>Send Type</th><th style={{ width: 377 }}>Template</th><th style={{ width: 53 }}>Sort</th></tr></thead>
        <tbody>
          {rows.map((r, i) => {
            const on = sel.top > 0 && i + 1 >= sel.top && i + 1 < sel.top + sel.height;
            return (
              <tr key={r.EmailTemplateID} style={on ? { background: "#c7dcf3" } : undefined}>
                <td className="axf-sel" role="rowheader" aria-label={`select ${r.EmailTemplate}`} onClick={(e) => selectRow(i + 1, e.shiftKey)} style={{ cursor: "pointer" }} />
                <td>{r.EmailTemplateType}</td><td>{r.EmailTemplateSendType}</td>
                <td onDoubleClick={() => void retrieve(r.EmailTemplateID)} style={{ cursor: "default" }}>{r.EmailTemplate}</td>
                <td style={{ textAlign: "right" }}>{r.EmailTemplateSort}</td>
              </tr>);
          })}
        </tbody>
      </table>
    </div>
  );
  const fieldList = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrQueryFieldNames">
      <table className="axf-dstable"><thead><tr><th className="axf-sel" /><th style={{ width: 271 }}>Query Field Names</th></tr></thead>
        <tbody>{fields.map((f) => (
          <tr key={f}><td className="axf-sel" /><td onClick={() => setField(f)} style={{ background: field === f ? "#fff200" : undefined, cursor: "default" }}>{f}</td></tr>))}</tbody>
      </table>
    </div>
  );
  const txt = (k: keyof T, enabled = true, ref?: React.Ref<HTMLInputElement>, track = false) => ({
    node: <input aria-label={String(k)} ref={ref} disabled={!enabled} value={(t[k] as string | number | null | undefined) ?? ""}
      onChange={(e) => set({ [k]: e.target.value } as Partial<T>)}
      onSelect={track ? (e) => { const el = e.currentTarget; subjSel.current = { start: el.selectionStart ?? 0, end: el.selectionEnd ?? 0 }; } : undefined}
      style={{ width: "100%", height: "100%", boxSizing: "border-box", border: 0, background: enabled ? "#fff" : "#f2f2f2" }} />,
  });
  const opts = (xs: string[]) => [{ value: "", label: "" }, ...xs.map((x) => ({ value: x, label: x }))];
  const b: Record<string, Bind | undefined> = {
    cmdClose: { onClick: onClose },
    cmdPreview: { onClick: () => void doPreview() },
    cmdHelp: { onClick: () => openHelp("Email/Text Templates") },
    cboEmailTemplateTypeFilter: { selected: typeF, options: opts(TYPES), onSelect: (v) => { setTypeF(v); setSel({ top: 0, height: 0 }); void reload(v, sendF, search); } },
    cboEmailTemplateSendTypeFilter: { selected: sendF, options: opts(["Email", "Text", "Letter", "Postcard"]), onSelect: (v) => { setSendF(v); setSel({ top: 0, height: 0 }); void reload(typeF, v, search); } },
    txtSearchFor: { input: { value: search, onChange: (v) => { setSearch(v); void reload(typeF, sendF, v); } } },
    sfrEmailTemplatesList: { node: list },
    cmdUp: { onClick: () => void move("up") },
    cmdDown: { onClick: () => void move("down") },
    cmdDelete: { onClick: del },
    txtEmailTemplate: { value: t.EmailTemplate ?? "" },
    cmdNew: { onClick: doNew },
    cmdSave: { onClick: () => void save() },
    cmdCancel: { onClick: () => ask({ title: "Cancel Template Changes?", text: "You will lose any changes that you have made to the currently selected template.  Continue?",
      onYes: () => void retrieve(t.EmailTemplateID) }) },
    cmdCopy: { onClick: doCopy },
    cmdRename: { onClick: doRename },
    cboEmailTemplateType: { selected: t.EmailTemplateType ?? "", options: opts(TYPES), onSelect: (v) => void pickType(v) },
    txtEmailTemplateSort: { value: t.EmailTemplateSort ?? "" },
    cboEmailTemplateQuery: { selected: t.EmailTemplateQuery ?? "", options: opts(queries), onSelect: (v) => void pickQuery(v) },
    cboEmailTemplateSendType: { selected: t.EmailTemplateSendType ?? "", options: opts(sendTypesFor(t.EmailTemplateType)), onSelect: pickSendType },
    txtEmailTemplateFutureCallDays: { node: <input aria-label="EmailTemplateFutureCallDays" value={t.EmailTemplateFutureCallDays ?? ""} inputMode="numeric"
      onChange={(e) => set({ EmailTemplateFutureCallDays: e.target.value === "" || Number.isNaN(Number(e.target.value)) ? null : Number(e.target.value) })}
      style={{ width: "100%", height: "100%", boxSizing: "border-box", border: 0, textAlign: "right" }} /> },
    txtEmailTemplateAddresses: txt("EmailTemplateAddresses", en.addresses),
    txtEmailTemplateAddressesCc: txt("EmailTemplateAddressesCc", en.addresses),
    txtEmailTemplateAddressesBcc: txt("EmailTemplateAddressesBcc", en.addresses),
    cmdAddressesComments: { onClick: () => msg("Separate email addresses with a semicolon and no spaces, like:\nmary@plumber.com;larry@plumber.com", "Addresses") },
    txtEmailTemplateSubject: txt("EmailTemplateSubject", en.subject, subj, true),
    cmdInsertIntoSubject: { onClick: () => insertField("subject"), disabled: !en.subject },
    txtEmailTemplateBody: { node: <div ref={body} contentEditable={en.body} suppressContentEditableWarning aria-label="EmailTemplateBody" role="textbox"
      onKeyUp={() => { const s = window.getSelection(); if (s?.rangeCount) bodyRange.current = s.getRangeAt(0).cloneRange(); }}
      onMouseUp={() => { const s = window.getSelection(); if (s?.rangeCount) bodyRange.current = s.getRangeAt(0).cloneRange(); }}
      style={{ width: "100%", height: "100%", boxSizing: "border-box", overflowY: "auto", padding: 3, outline: "none", background: en.body ? "#fff" : "#f2f2f2",
               whiteSpace: st === "Text" ? "pre-wrap" : undefined }} /> },
    lblBody: { cap: st === "Letter" ? "Letter" : st === "Postcard" ? "Postcard" : st === "Text" ? "Text" : st ? "Email" : "Body" },
    cmdInsertIntoBody: { onClick: () => insertField("body"), disabled: !en.body },
    cmdInsertEmployeeBioIntoBody: { onClick: () => insertBody("[Employee Bio]"), disabled: !en.bio },
    cmdInsertSignatureIntoBody: { onClick: () => insertBody("[Signature]"), disabled: !en.pictures },
    cmdInsertLogoIntoBody: { onClick: () => insertBody("[Logo]"), disabled: !en.pictures },
    imgSignature: { node: <Img path={t.EmailTemplateSignaturePath} /> },
    imgLogo: { node: <Img path={t.EmailTemplateLogoPath} /> },
    cmdGetSignature: { onClick: () => browse("Signature"), disabled: !en.pictures },
    cmdRemoveSignature: { onClick: () => set({ EmailTemplateSignaturePath: null }), disabled: !en.pictures },
    cmdGetLogo: { onClick: () => browse("Logo"), disabled: !en.pictures },
    cmdRemoveLogo: { onClick: () => set({ EmailTemplateLogoPath: null }), disabled: !en.pictures },
    cboCompanyAddress: { selected: addr, disabled: !en.pictures, onSelect: setAddr, options: [{ value: "", label: "" }, ...addrs.map((a) => ({ value: a.name, label: a.name }))] },
    txtCompanyAddress: { node: <div style={{ whiteSpace: "pre-wrap", fontSize: 11, padding: 2 }}>{addrs.find((a) => a.name === addr)?.modified ?? ""}</div> },
    cmdInsertAddressIntoBody: { disabled: !en.pictures, onClick: () => { const a = addrs.find((x) => x.name === addr); if (a?.modified) insertBody(a.modified); } },
    sfrQueryFieldNames: { node: fieldList },
    cboEmailTemplateReportID: { selected: t.EmailTemplateReportID == null ? "" : String(t.EmailTemplateReportID), disabled: !en.report, onSelect: pickReport,
      options: [{ value: "", label: "" }, ...reports.map((r) => ({ value: String(r.id), label: r.name ?? "" }))] },
    cmdBuild: { onClick: () => void build() },
    cmdBuildComments: { onClick: () => msg("Use the Build button to add content to the Newsletter.  The button will Save this screen before opening the newsletter screen.", "Build") },
  };
  const pb: Record<string, Bind | undefined> = preview ? {
    txtEmailTemplateSubject: { value: preview.subject ?? "", hidden: !preview.subject_visible },
    Label205: { hidden: !preview.subject_visible },
    lblBody: { cap: preview.label },
    txtEmailTemplateBody: { node: <div aria-label="Preview body" style={{ width: "100%", height: "100%", overflowY: "auto", padding: 3, whiteSpace: preview.label === "Text" ? "pre-wrap" : undefined }}
      dangerouslySetInnerHTML={{ __html: preview.label === "Text" ? (preview.body ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;") : cleanRich(preview.body ?? "") }} /> },
    cmdOK: { onClick: () => setPreview(null) },
    cmdHelp: { onClick: () => openHelp("Email/Text Preview") },
  } : {};
  return (
    <div style={{ position: "fixed", inset: 0, zIndex: 1650 }}>
      <AccessWindow form={FORM} binds={b} onClose={onClose} title={FORM.caption ?? "Email/Text/Letter/Postcard Templates"} />
      <input ref={fileInput} type="file" accept="image/*" hidden aria-label="Select Image File (jpg or png)" onChange={(e) => { void onFile(e.target.files?.[0]); e.target.value = ""; }} />
      {preview && (
        <div style={{ position: "fixed", inset: 0, zIndex: 1700 }}>
          <AccessWindow form={PREVIEW} binds={pb} onClose={() => setPreview(null)} title={preview.caption} />
        </div>)}
      {input && <InputBox title={input.title} prompt={input.prompt} onOk={input.onOk} onCancel={() => setInput(null)} />}
    </div>
  );
}
