"use client";
import { useState } from "react";
import type { Holiday, Shift, Site } from "@api";
import { call, useGet, useSend } from "@/shared/api";
import { Button, Check, Dialog, Head, Input, Load, Panel, Problem, Select, Table, Tag } from "@/shared/ui";
import { day, today } from "@/shared/words";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

export function Shifts() {
  const q = useGet<Shift[]>("/shifts");
  const [open, setOpen] = useState<Shift | "new" | null>(null);
  return (
    <>
      <Head title="Shifts and holidays"><Button look="main" onClick={() => setOpen("new")}>Add a shift</Button></Head>
      <Panel className="mb-8">
        <Load q={q} empty="No shifts yet. Add the first one.">{(shifts) => (
          <Table heads={["Shift", "Time", "Weekly off", "Half day under", "People", ""]}>
            {shifts.map((s) => <tr key={s.id}><td className="font-medium">{s.name} {!s.active && <Tag>Closed</Tag>}</td><td className="whitespace-nowrap">{s.start_time.slice(0, 5)} to {s.end_time.slice(0, 5)}{s.crosses_midnight && " next day"}</td><td>{s.weekly_offs.map((d) => DAYS[d - 1]).join(", ") || "None"}</td><td>{(s.half_day_minutes / 60).toFixed(1)} hours</td><td>{s.people}</td><td><Button small onClick={() => setOpen(s)}>Change</Button></td></tr>)}
          </Table>
        )}</Load>
      </Panel>
      <Holidays />
      {open && <ShiftForm shift={open === "new" ? null : open} close={() => setOpen(null)} />}
    </>
  );
}

function ShiftForm({ shift, close }: { shift: Shift | null; close: () => void }) {
  const [v, setV] = useState({ name: shift?.name ?? "", start_time: shift?.start_time.slice(0, 5) ?? "09:00", end_time: shift?.end_time.slice(0, 5) ?? "18:00", weekly_offs: shift?.weekly_offs ?? [7], half_day_minutes: shift?.half_day_minutes ?? 270, active: shift?.active ?? true, from_date: today() });
  const save = useSend(() => call(shift ? "PUT" : "POST", shift ? `/shifts/${shift.id}` : "/shifts", v), close);
  return (
    <Dialog title={shift ? `Change ${shift.name}` : "Add a shift"} onClose={close}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Input label="Name" required maxLength={120} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
        <div className="grid grid-cols-2 gap-4"><Input label="Start" type="time" required value={v.start_time} onChange={(e) => setV({ ...v, start_time: e.target.value })} /><Input label="End" type="time" required value={v.end_time} onChange={(e) => setV({ ...v, end_time: e.target.value })} help={v.end_time < v.start_time ? "Ends on the next day." : undefined} /></div>
        <fieldset><legend className="font-medium">Weekly off</legend><div className="grid grid-cols-2 sm:grid-cols-3">{DAYS.map((d, i) => <Check key={d} label={d} checked={v.weekly_offs.includes(i + 1)} onChange={(e) => setV({ ...v, weekly_offs: e.target.checked ? [...v.weekly_offs, i + 1] : v.weekly_offs.filter((x) => x !== i + 1) })} />)}</div></fieldset>
        <Input label="Half day when under (hours)" type="number" step={0.25} min={0.25} max={16} required value={v.half_day_minutes / 60} onChange={(e) => setV({ ...v, half_day_minutes: Math.round(Number(e.target.value) * 60) })} />
        {shift && <><Input label="New times start on" type="date" min={today()} required value={v.from_date} onChange={(e) => setV({ ...v, from_date: e.target.value })} help="Older days keep the old times." /><Check label="This shift is in use" checked={v.active} onChange={(e) => setV({ ...v, active: e.target.checked })} /></>}
        <Problem error={save.error} /><Button type="submit" look="main" busy={save.isPending}>Save shift</Button>
      </form>
    </Dialog>
  );
}

function Holidays() {
  const [year, setYear] = useState(Number(today().slice(0, 4)));
  const q = useGet<Holiday[]>(`/holidays?year=${year}`);
  const sites = useGet<Site[]>("/sites");
  const [v, setV] = useState({ day: "", name: "", site_id: "" });
  const add = useSend(() => call("POST", "/holidays", { ...v, site_id: v.site_id || null }), () => setV({ day: "", name: "", site_id: "" }));
  const remove = useSend((id: string) => call("DELETE", `/holidays/${id}`));
  return (
    <Panel>
      <div className="flex items-center justify-between border-b border-line p-4"><h2 className="text-lg font-semibold">Holidays {year}</h2><div className="flex gap-2"><Button small onClick={() => setYear(year - 1)}>{year - 1}</Button><Button small onClick={() => setYear(year + 1)}>{year + 1}</Button></div></div>
      <form className="grid items-start gap-3 border-b border-line p-4 sm:grid-cols-[10rem_1fr_12rem_auto]" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <Input label="Date" type="date" required value={v.day} onChange={(e) => setV({ ...v, day: e.target.value })} /><Input label="Name" required maxLength={120} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} />
        <Select label="For" value={v.site_id} onChange={(e) => setV({ ...v, site_id: e.target.value })}><option value="">All sites</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
        <Button type="submit" className="sm:mt-7.5" busy={add.isPending}>Add</Button>
      </form>
      {(add.error ?? remove.error) && <div className="p-4"><Problem error={add.error ?? remove.error} /></div>}
      <Load q={q} empty="No holidays in this year yet.">{(list) => <Table heads={["Date", "Name", "For", ""]}>{list.map((h) => <tr key={h.id}><td>{day(h.day)}</td><td>{h.name}</td><td>{h.site_name ?? "All sites"}</td><td className="text-right"><Button small look="danger" busy={remove.isPending && remove.variables === h.id} onClick={() => remove.mutate(h.id)}>Remove<span className="sr-only"> {h.name}</span></Button></td></tr>)}</Table>}</Load>
    </Panel>
  );
}
