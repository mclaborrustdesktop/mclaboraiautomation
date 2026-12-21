"use client";

/* frmHelpTopics ("Help Topics"; This Week cmdHelp = OpenHelpTopics("Tracking")), drawn from its SaveAsText geometry with the
 * frmHelpTopicTitlesHolding datasheet (Topics; Screen shown only while editing). Ported from the VBA:
 *   Form_Load      - filter (HelpTopicObjectName='Tracking') OR HelpTopicID In (8,17); <= 2 rows primes Screen = 'Tracking',
 *                    Admin = False; tglEdit off ("Edit Topic"); ShowControls
 *   Topic click    - SetHelpTopicID + GetData, editing off
 *   tglEdit        - "Editing..." / "Edit Topic"; EnableControls shows Save / Cancel / New / Up / Down / Delete / Screen / Step by
 *                    Step path / Browse / Admin and unlocks the text boxes
 *   New / Cancel / Save (Valid: Screen, Topic Title, repeated Screen + Title, Topic Text) - Insert clears the filter
 *   Up / Down / Delete - the gray record selectors (SelTop / SelHeight) and the exact messages
 *   SEARCH (Change) - Screen / Title / Text Like '*x*', ANDed with the screen filter; All Topics clears both
 *   Print This Topic / Print All Topics - rptHelpTopics (Valid first, like RunReport); Step by Step - opens the link
 *   Browse - the office "<RootFolder>\00 Help" file dialog: not reachable from the website (the path can be typed). */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { api, describeError, downloadFile } from "@/lib/api";
import { AccessWindow } from "./AccessForm";
import { FORMS } from "./access-forms";
import type { Bind } from "./AccessHeader";

const FORM = FORMS.frmHelpTopics;
type Topic = Awaited<ReturnType<typeof api.helpTopics>>[number];
type Edit = { HelpTopicID: number | null; HelpTopicObjectName: string; HelpTopicTitle: string; HelpTopicText: string;
              HelpTopicStepByStepPath: string; HelpTopicAdmin: boolean };

const ALLOWED = new Set(["DIV", "P", "BR", "B", "STRONG", "I", "EM", "U", "FONT", "UL", "OL", "LI", "SPAN"]);
/** Access rich text (a small HTML subset): keep those tags and font colour / face / size only. */
export function cleanRich(html: string): string {
  if (typeof window === "undefined") return "";
  const doc = new DOMParser().parseFromString(`<div>${html}</div>`, "text/html");
  const walk = (n: Element) => {
    for (const c of [...n.children]) {
      if (!ALLOWED.has(c.tagName)) { c.replaceWith(...[...c.childNodes]); continue; }
      for (const a of [...c.attributes]) if (!(c.tagName === "FONT" && ["color", "face", "size"].includes(a.name))) c.removeAttribute(a.name);
      walk(c);
    }
  };
  const root = doc.body.firstElementChild as Element;
  walk(root);
  return root.innerHTML;
}

export default function HelpTopics({ objectName, onClose, msg, ask, editable }: {
  objectName: string; onClose: () => void; msg: (t: string, title?: string) => void;
  ask: (title: string, text: string, onYes: () => void) => void; editable: boolean;
}) {
  const [all, setAll] = useState<Topic[]>([]);
  const [screenFilter, setScreenFilter] = useState(true);   // the Form_Load filter; cleared by All Topics / an insert
  const [search, setSearch] = useState("");
  const [cur, setCur] = useState<Edit | null>(null);
  const [editing, setEditing] = useState(false);
  const [sel, setSel] = useState<{ top: number; height: number } | null>(null);   // 1-based SelTop, SelHeight
  const [show, setShow] = useState<Record<string, boolean>>({});
  const textRef = useRef<HTMLDivElement>(null);
  const loaded = useRef(false);

  const load = useCallback(async () => { try { const t = await api.helpTopics(); setAll(t); return t; } catch (e) { msg(describeError(e)); return []; } }, [msg]);
  const rows = useMemo(() => all.filter((t) => (!screenFilter || t.HelpTopicObjectName === objectName || t.HelpTopicID === 8 || t.HelpTopicID === 17)
    && (!search || [t.HelpTopicObjectName, t.HelpTopicTitle, t.HelpTopicText].some((v) => (v ?? "").toLowerCase().includes(search.toLowerCase())))),
    [all, screenFilter, search, objectName]);

  useEffect(() => {   // Form_Load
    if (loaded.current) return; loaded.current = true;
    api.showControls("frmHelpTopics").then(setShow).catch(() => {});
    load().then((t) => {
      const f = t.filter((x) => x.HelpTopicObjectName === objectName || x.HelpTopicID === 8 || x.HelpTopicID === 17);
      if (f.length <= 2) setCur({ HelpTopicID: null, HelpTopicObjectName: objectName, HelpTopicTitle: "", HelpTopicText: "", HelpTopicStepByStepPath: "", HelpTopicAdmin: false });
    });
  }, [load, objectName]);
  useEffect(() => { if (textRef.current && !editing) textRef.current.innerHTML = cleanRich(cur?.HelpTopicText ?? ""); }, [cur, editing]);

  const getData = (t: Topic) => setCur({ HelpTopicID: t.HelpTopicID, HelpTopicObjectName: t.HelpTopicObjectName ?? "", HelpTopicTitle: t.HelpTopicTitle ?? "",
    HelpTopicText: t.HelpTopicText ?? "", HelpTopicStepByStepPath: t.HelpTopicStepByStepPath ?? "", HelpTopicAdmin: !!t.HelpTopicAdmin });
  const readText = () => (textRef.current ? cleanRich(textRef.current.innerHTML) : cur?.HelpTopicText ?? "");

  const save = async (): Promise<boolean> => {   // cmdSave_Click
    if (!cur) return false;
    const body = { HelpTopicObjectName: cur.HelpTopicObjectName || null, HelpTopicTitle: cur.HelpTopicTitle || null,
      HelpTopicText: readText().replace(/^(<div><br><\/div>|<br>)$/, "") || null, HelpTopicStepByStepPath: cur.HelpTopicStepByStepPath || null,
      HelpTopicAdmin: cur.HelpTopicAdmin };
    try {
      const r = cur.HelpTopicID == null ? await api.helpTopicInsert(body) : await api.helpTopicUpdate(cur.HelpTopicID, body);
      if (!r.ok) { msg(r.message ?? "", r.title); (document.querySelector(`[data-ax="${r.focus}"]`) as HTMLElement | null)?.focus(); return false; }
      await load();
      if (r.saved === "Insert") { setScreenFilter(false); setSearch(""); }
      if (r.topic) getData(r.topic);
      setEditing(false);
      return true;
    } catch (e) { msg(describeError(e), "cmdSave_Click()"); return false; }
  };
  const selIds = () => rows.map((r) => r.HelpTopicID);
  const needSel = (verb: string, title: string) => {
    if (!rows.length) return true;
    if (!sel || sel.height === 0) { msg(`Please use your mouse to select some records.  Click on the gray bar(s) to the left of the record(s) that you wish to ${verb}.`, title); return true; }
    return false;
  };
  const move = async (dir: "up" | "down") => {
    if (needSel("move", dir === "up" ? "Move Up" : "Move Down")) return;
    try {
      const r = await api.helpTopicMove(dir, { ids: selIds(), sel_top: sel!.top, sel_height: sel!.height });
      if (!r.ok) { if (r.message) msg(r.message, r.title); return; }
      const t = await load();
      const ordered = t.filter((x) => rows.some((y) => y.HelpTopicID === x.HelpTopicID));
      const k = ordered.findIndex((x) => x.HelpTopicSort === r.sel_sort);
      setSel(k >= 0 ? { top: k + 1, height: r.sel_height ?? sel!.height } : null);
    } catch (e) { msg(describeError(e), dir === "up" ? "cmdUp_Click()" : "cmdDown_Click()"); }
  };
  const del = () => {
    if (needSel("delete", "Delete")) return;
    ask("Delete?", "Are you sure that you want to delete the selected records?", async () => {
      try {
        const gone = rows.slice(sel!.top - 1, sel!.top - 1 + sel!.height).map((r) => r.HelpTopicID);
        await api.helpTopicDelete({ ids: selIds(), sel_top: sel!.top, sel_height: sel!.height });
        await load(); setSel(null);
        if (cur?.HelpTopicID != null && gone.includes(cur.HelpTopicID)) { newTopic(); setEditing(false); }
      } catch (e) { msg(describeError(e), "cmdDelete_Click()"); }
    });
  };
  const newTopic = () => setCur({ HelpTopicID: null, HelpTopicObjectName: objectName, HelpTopicTitle: "", HelpTopicText: "", HelpTopicStepByStepPath: "", HelpTopicAdmin: false });
  const print = async (one: boolean) => {   // cmdPrintThisTopic / cmdPrintAllTopics: save when editing, RunReport (Valid first)
    if (editing && !(await save())) return;
    if (!cur?.HelpTopicObjectName) { msg("Please enter a value for Screen.", "Missing Information"); return; }
    if (!cur?.HelpTopicTitle) { msg("Please enter a value for Topic Title.", "Missing Information"); return; }
    try {
      const { blob } = await downloadFile(`/api/tracking/help-topics/report${one && cur?.HelpTopicID != null ? `?ids=${cur.HelpTopicID}` : ""}`);
      if (!window.open(URL.createObjectURL(blob), "_blank")) msg("The browser blocked the report window - allow pop-ups for this site.");
    } catch (e) { msg(describeError(e), "RunReport()"); }
  };

  const ed = editing;
  const inSel = (i: number) => !!sel && i + 1 >= sel.top && i + 1 < sel.top + sel.height;
  const grid = (
    <div className="axf-ds" style={{ height: "100%" }} aria-label="sfrHelpTopicTitlesHolding">
      <table className="axf-dstable" style={{ tableLayout: "fixed", width: "max-content" }}>
        <thead><tr><th className="axf-sel" /><th style={{ width: 438 }}>Topics</th>{ed && <th style={{ width: 118 }}>Screen</th>}</tr></thead>
        <tbody>{rows.map((t, i) => (
          <tr key={t.HelpTopicID} className={inSel(i) ? "axf-selrow" : cur?.HelpTopicID === t.HelpTopicID ? "axf-cur" : undefined}>
            <td className="axf-sel" role="rowheader" aria-label={`Select topic ${t.HelpTopicTitle ?? ""}`} style={{ cursor: "pointer" }}
                onClick={(e) => setSel((s) => e.shiftKey && s ? { top: Math.min(s.top, i + 1), height: Math.abs(i + 1 - s.top) + 1 } : { top: i + 1, height: 1 })}>
              {cur?.HelpTopicID === t.HelpTopicID ? "▶" : ""}</td>
            <td style={{ cursor: "pointer", background: inSel(i) ? "#cfe3f7" : undefined }}
                onClick={() => { getData(t); setEditing(false); setSel(null); }}>{t.HelpTopicTitle ?? ""}</td>
            {ed && <td>{t.HelpTopicObjectName ?? ""}</td>}
          </tr>))}
        </tbody>
      </table>
      <div className="axf-recnav">Record: {rows.length ? 1 : 0} of {rows.length}{screenFilter || search ? " (Filtered)" : ""}</div>
    </div>
  );
  const vis = (n: string) => show[n] !== false;
  const binds: Record<string, Bind | undefined> = {
    cmdClose: { onClick: onClose },
    cmdPrintThisTopic: { onClick: () => print(true) },
    cmdPrintAllTopics: { hidden: !vis("cmdPrintAllTopics"), onClick: () => print(false) },
    sfrHelpTopicTitlesHolding: { node: grid },
    tglEdit: { hidden: !vis("tglEdit") || !editable, checked: ed, cap: ed ? "Editing..." : "Edit Topic", onCheck: (v) => setEditing(v), onClick: () => setEditing((x) => !x) },
    cmdSave: { hidden: !ed, onClick: () => { void save(); } },
    cmdCancel: { hidden: !ed, onClick: () => { const t = all.find((x) => x.HelpTopicID === cur?.HelpTopicID); if (t) getData(t); } },
    cmdNew: { hidden: !ed, onClick: newTopic },
    cmdUp: { hidden: !ed, onClick: () => move("up") },
    cmdDown: { hidden: !ed, onClick: () => move("down") },
    cmdDelete: { hidden: !ed, onClick: del },
    cmdAllTopics: { hidden: !vis("cmdAllTopics"), onClick: () => { setSearch(""); setScreenFilter(false); } },
    lblHelpTopicObjectName: { hidden: !ed }, lblHelpTopicTitle: { hidden: !ed }, lblHelpTopicText: { hidden: !ed },
    txtHelpTopicObjectName: ed ? { input: { value: cur?.HelpTopicObjectName ?? "", onChange: (v) => setCur((c) => c && { ...c, HelpTopicObjectName: v }) } } : { hidden: true },
    txtHelpTopicTitle: ed ? { input: { value: cur?.HelpTopicTitle ?? "", onChange: (v) => setCur((c) => c && { ...c, HelpTopicTitle: v }) } } : { value: cur?.HelpTopicTitle ?? "" },
    txtHelpTopicText: { node: <div ref={textRef} aria-label="Topic Text" contentEditable={ed} suppressContentEditableWarning
                                   onBlur={() => setCur((c) => c && { ...c, HelpTopicText: readText() })}
                                   style={{ width: "100%", height: "100%", overflowY: "auto", padding: 3, boxSizing: "border-box", background: "#fff", outline: "none",
                                            fontFamily: "Calibri, Carlito, sans-serif", fontSize: "11pt" }} /> },
    txtHelpTopicStepByStepPath: ed ? { input: { value: cur?.HelpTopicStepByStepPath ?? "", onChange: (v) => setCur((c) => c && { ...c, HelpTopicStepByStepPath: v }) } } : { hidden: true },
    cmdBrowse: { hidden: !ed, onClick: () => msg("The Step by Step files are in the office folder <RootFolder>\\00 Help, which the website cannot open. Type the link instead.", "cmdBrowse_Click()") },
    cmdStepByStep: { onClick: () => { const p = cur?.HelpTopicStepByStepPath; if (p) window.open(p, "_blank"); } },
    chkHelpTopicAdmin: { hidden: !ed, checked: !!cur?.HelpTopicAdmin, onCheck: (v) => setCur((c) => c && { ...c, HelpTopicAdmin: v }) },
    txtSearchFor: { input: { value: search, onChange: setSearch } },
  };
  return <AccessWindow form={FORM} binds={binds} onClose={onClose} title={FORM.caption ?? "Help Topics"} sections={["FormHeader", "Section", "FormFooter"]} fixedSize />;
}
