"use client";
import { useState } from "react";
import type { Setting } from "@api";
import { call, useGet, useSend } from "@/shared/api";
import { Button, Dialog, Head, Input, Load, Panel, Problem, Select } from "@/shared/ui";
import { today } from "@/shared/words";

const show = (v: unknown) => (v === true ? "Yes" : v === false ? "No" : String(v));

export function SettingsPage() {
  const q = useGet<Setting[]>("/settings");
  const [open, setOpen] = useState<Setting | null>(null);
  return (
    <>
      <Head title="Settings" note="Company rules. A change starts on the day you choose, and older days keep the old rule." />
      <Panel><Load q={q}>{(rows) => <ul>{rows.map((s) => (
        <li key={s.key} className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-5 last:border-0"><div className="max-w-xl"><h2 className="font-medium">{s.label}</h2><p className="text-soft">{s.help}</p></div><div className="flex items-center gap-4"><b className="tabular-nums">{show(s.value)}</b><Button small onClick={() => setOpen(s)}>Change<span className="sr-only"> {s.label}</span></Button></div></li>
      ))}</ul>}</Load></Panel>
      {open && <Form s={open} close={() => setOpen(null)} />}
    </>
  );
}
function Form({ s, close }: { s: Setting; close: () => void }) {
  const [value, setValue] = useState(String(s.value));
  const [from, setFrom] = useState(today());
  const kind = typeof s.default;
  const save = useSend(() => call("PUT", `/settings/${s.key}`, { value: kind === "number" ? Number(value) : kind === "boolean" ? value === "true" : value, from_date: from }), close);
  const isDate = kind === "string" && /^\d{4}-\d\d-\d\d$/.test(String(s.default));
  return (
    <Dialog title={s.label} onClose={close}><form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
      <p className="text-soft">{s.help}</p>
      {kind === "boolean" ? <Select label="Value" value={value} onChange={(e) => setValue(e.target.value)}><option value="true">Yes</option><option value="false">No</option></Select>
        : <Input label="Value" required type={kind === "number" ? "number" : isDate ? "date" : "text"} step="any" value={value} onChange={(e) => setValue(e.target.value)} help={`Normally ${show(s.default)}.`} />}
      <Input label="Starts on" type="date" required min={today()} value={from} onChange={(e) => setFrom(e.target.value)} />
      <Problem error={save.error} /><Button type="submit" look="main" busy={save.isPending}>Save</Button>
    </form></Dialog>
  );
}
