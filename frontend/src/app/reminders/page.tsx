"use client";

import { Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { PageHeader } from "@/components/ui";

/* The Access menu's Reminders, rebuilt for the web. The office Access reminders live in office-only
   tables that are not part of the synchronized mirror, so these are personal reminders saved in THIS
   browser only — nothing is written to any company database. */

type Reminder = { text: string; done: boolean; added: string };
const KEY = "mclabor.reminders";

export default function RemindersPage() {
  return (
    <AppShell>
      <Reminders />
    </AppShell>
  );
}

function Reminders() {
  const [items, setItems] = useState<Reminder[]>([]);
  const [text, setText] = useState("");
  const [loaded, setLoaded] = useState(false);

  useEffect(() => {
    try { setItems(JSON.parse(localStorage.getItem(KEY) || "[]")); } catch { /* fresh start */ }
    setLoaded(true);
  }, []);
  const save = (next: Reminder[]) => {
    setItems(next);
    try { localStorage.setItem(KEY, JSON.stringify(next)); } catch { /* private mode */ }
  };

  const add = (e: React.FormEvent) => {
    e.preventDefault();
    const t = text.trim();
    if (!t) return;
    save([{ text: t, done: false, added: new Date().toISOString().slice(0, 10) }, ...items]);
    setText("");
  };

  return (
    <>
      <PageHeader
        title="Reminders"
        subtitle="Personal reminders, saved only in this browser on this computer — other MC Labor staff cannot see them. The office Access reminders (tblReminders) are not part of the 33 synchronized tables."
      />
      <div className="card mx-auto max-w-2xl p-5">
        <form onSubmit={add} className="flex gap-2">
          <input
            className="input"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="e.g. Review staffing for the Burnett job"
            maxLength={160}
            aria-label="New reminder"
          />
          <button type="submit" className="btn-primary shrink-0"><Plus className="h-4 w-4" /> Add</button>
        </form>
        <div className="mt-4 divide-y divide-[#e4e8de]">
          {!loaded ? null : items.length === 0 ? (
            <p className="py-6 text-center text-sm text-slate-500">No reminders yet.</p>
          ) : (
            items.map((r, i) => (
              <div key={`${r.added}-${i}`} className="flex items-center gap-3 py-2.5">
                <input
                  type="checkbox"
                  checked={r.done}
                  onChange={(e) => save(items.map((x, j) => (j === i ? { ...x, done: e.target.checked } : x)))}
                  aria-label="Done"
                />
                <span className={`flex-1 text-sm ${r.done ? "text-slate-400 line-through" : "text-slate-800"}`}>{r.text}</span>
                <span className="text-xs text-slate-400">{r.added}</span>
                <button
                  type="button"
                  className="rounded-[2px] p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  onClick={() => save(items.filter((_, j) => j !== i))}
                  aria-label="Delete reminder"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </>
  );
}
