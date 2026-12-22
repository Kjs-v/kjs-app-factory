"use client";
import { useState } from "react";
import type { LeaveRequest, LeaveType, Site } from "@api";
import { call, useGet, useList, useMe, useSend } from "@/shared/api";
import { Area, Button, Check, Dialog, Head, Input, Load, More, Panel, Problem, Select, Table, Tag, useParam } from "@/shared/ui";
import { monthName, shiftMonth, today } from "@/shared/words";
import { count, dates, HALF } from "./words";

export function Leave() {
  const manage = useMe().data?.permissions.includes("leave.manage") ?? false;
  const [tab, setTab] = useParam("tab", "away");
  return (
    <>
      <Head title="Leave" note="New requests are under Approvals. The supervisor decides first, then HR." />
      {manage && <div className="mb-4 flex flex-wrap gap-2">{[["away", "Who is away"], ["types", "Leave types"]].map(([k = "", text]) => <Button key={k} look={tab === k ? "main" : "plain"} aria-pressed={tab === k} onClick={() => setTab(k)}>{text}</Button>)}</div>}
      {manage && tab === "types" ? <Types /> : <Away />}
    </>
  );
}

function Away() {
  const [month, setMonth] = useParam("month", today().slice(0, 7));
  const [site, setSite] = useParam("site");
  const sites = useGet<Site[]>("/sites");
  const end = new Date(Date.UTC(Number(month.slice(0, 4)), Number(month.slice(5)), 0)).toISOString().slice(0, 10);
  const q = useList<LeaveRequest>("/leave/away", { start: `${month}-01`, end, site_id: site });
  return (
    <Panel>
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line p-4">
        <div className="flex items-center gap-3"><Button small onClick={() => setMonth(shiftMonth(month, -1))}>Earlier</Button><h2 className="font-semibold">{monthName(month)}</h2><Button small onClick={() => setMonth(shiftMonth(month, 1))}>Later</Button></div>
        <div className="w-full sm:w-56"><Select label="Site" value={site} onChange={(e) => setSite(e.target.value)}><option value="">All sites</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select></div>
      </div>
      <Load q={{ ...q, data: q.items }} empty="Nobody has approved leave in this month.">{(items) => (
        <Table heads={["Employee", "Site", "Leave", "Dates", "Days"]}>{items.map((r) => (
          <tr key={r.id}>
            <td><span className="font-medium">{r.name}</span><div className="text-sm text-soft">{r.employee_code}</div></td><td>{r.site_name ?? "–"}</td>
            <td>{r.type_name} {r.start_day <= today() && r.end_day >= today() && <Tag tone="calm">Away today</Tag>}</td><td>{dates(r)}{r.half && <div className="text-sm text-soft">{HALF[r.half]}</div>}</td><td>{count(r.days)}</td>
          </tr>
        ))}</Table>
      )}</Load>
      <More q={q} />
    </Panel>
  );
}

function credits(t: LeaveType): string {
  if (!t.uses_balance) return "No balance needed";
  return t.credit_every === "never" ? "Given by hand" : `${count(t.credit_days ?? 0)} every ${t.credit_every}`;
}
function Types() {
  const q = useGet<LeaveType[]>("/leave/types");
  const [open, setOpen] = useState<LeaveType | "new" | "give" | null>(null);
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2"><Button look="main" onClick={() => setOpen("new")}>Add a leave type</Button><Button onClick={() => setOpen("give")}>Give days to many people</Button></div>
      <Panel>
        <Load q={q} empty="No leave types yet. Add the first one.">{(types) => (
          <Table heads={["Type", "Pay", "Days", "Kept at the end of the year", ""]}>{types.map((t) => (
            <tr key={t.id}><td><span className="font-medium">{t.name}</span> {!t.active && <Tag>Switched off</Tag>}<div className="text-sm text-soft">{t.code}</div></td><td>{t.paid ? "Paid" : "Unpaid"}</td><td>{credits(t)}</td>
              <td>{!t.uses_balance ? "–" : t.carry_max == null ? "All" : `At most ${count(t.carry_max)}`}</td><td><Button small onClick={() => setOpen(t)}>Change</Button></td></tr>
          ))}</Table>
        )}</Load>
      </Panel>
      {open === "give" ? <GiveMany types={q.data ?? []} close={() => setOpen(null)} /> : open && <TypeForm type={open === "new" ? null : open} close={() => setOpen(null)} />}
    </>
  );
}

function TypeForm({ type, close }: { type: LeaveType | null; close: () => void }) {
  const [v, setV] = useState({
    code: type?.code ?? "", name: type?.name ?? "", paid: type?.paid ?? true, half_day: type?.half_day ?? true, uses_balance: type?.uses_balance ?? true, active: type?.active ?? true,
    credit_every: (type?.credit_every ?? "never") as string, credit_days: String(type?.credit_days ?? ""), credit_from: type?.credit_from ?? `${today().slice(0, 7)}-01`, carry: type?.carry_max == null ? "" : String(type.carry_max),
  });
  const auto = v.paid && v.uses_balance && v.credit_every !== "never";
  const save = useSend(() => call(type ? "PUT" : "POST", type ? `/leave/types/${type.id}` : "/leave/types", {
    code: v.code, name: v.name, paid: v.paid, half_day: v.half_day, active: v.active, uses_balance: v.paid && v.uses_balance, credit_every: auto ? v.credit_every : "never",
    credit_days: auto ? Number(v.credit_days) : 0, credit_from: auto ? v.credit_from : null, carry_max: v.paid && v.uses_balance && v.carry !== "" ? Number(v.carry) : null,
  }), close);
  return (
    <Dialog title={type ? `Change ${type.name}` : "Add a leave type"} onClose={close}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <div className="grid grid-cols-[1fr_7rem] gap-4"><Input label="Name" required maxLength={60} value={v.name} onChange={(e) => setV({ ...v, name: e.target.value })} /><Input label="Short code" required maxLength={10} pattern="[A-Za-z0-9]+" value={v.code} onChange={(e) => setV({ ...v, code: e.target.value.toUpperCase() })} /></div>
        <div className="grid sm:grid-cols-2"><Check label="Paid" checked={v.paid} onChange={(e) => setV({ ...v, paid: e.target.checked })} /><Check label="Half days possible" checked={v.half_day} onChange={(e) => setV({ ...v, half_day: e.target.checked })} />
          {v.paid && <Check label="Counts down from a balance" checked={v.uses_balance} onChange={(e) => setV({ ...v, uses_balance: e.target.checked })} />}{type && <Check label="In use" checked={v.active} onChange={(e) => setV({ ...v, active: e.target.checked })} />}</div>
        {v.paid && v.uses_balance && <>
          <Select label="Give days by itself" value={v.credit_every} onChange={(e) => setV({ ...v, credit_every: e.target.value })}><option value="never">No, HR gives them by hand</option><option value="month">Every month</option><option value="year">Every year</option></Select>
          {auto && <div className="grid grid-cols-2 gap-4"><Input label={`Days each ${v.credit_every}`} type="number" min={0.5} max={366} step={0.5} required value={v.credit_days} onChange={(e) => setV({ ...v, credit_days: e.target.value })} /><Input label="Starting on" type="date" required min={[`${today().slice(0, 4)}-01-01`, type?.credit_from ?? "9999"].sort()[0]} value={v.credit_from} onChange={(e) => setV({ ...v, credit_from: e.target.value })} /></div>}
          {auto && <p className="text-sm text-soft">{v.credit_every === "year" ? "Whoever joins during the year gets the part for the months that are left." : "Whoever joins after the 15th starts with the next month."} Days already given don&apos;t change when you change this number.</p>}
          <Input label="Days kept at the end of the year" type="number" min={0} max={999} step={0.5} value={v.carry} onChange={(e) => setV({ ...v, carry: e.target.value })} help="The rest expires on 31 December. Empty means everything is kept." />
        </>}
        <Problem error={save.error} /><Button type="submit" look="main" busy={save.isPending}>Save leave type</Button>
      </form>
    </Dialog>
  );
}

function GiveMany({ types, close }: { types: LeaveType[]; close: () => void }) {
  const sites = useGet<Site[]>("/sites");
  const [who, setWho] = useState("");
  const [sure, setSure] = useState(false);
  return (
    <GiveForm title="Give days to many people" types={types} target={who === "all" ? { everybody: true } : { site_id: who }} ready={who !== "" && sure} close={close}>
      <Select label="To" required value={who} onChange={(e) => setWho(e.target.value)}><option value="">Choose</option><option value="all">Everybody in the company</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>Everybody at {s.name}</option>)}</Select>
      <Check label="I have checked the number. Taking it back needs a second entry with a minus." checked={sure} onChange={(e) => setSure(e.target.checked)} />
    </GiveForm>
  );
}

/** One key for each open form, so a double click counts once. */
export function GiveForm({ title, types, target, ready = true, close, children }: { title: string; types: LeaveType[]; target: object; ready?: boolean; close: () => void; children?: React.ReactNode }) {
  const own = types.filter((t) => t.uses_balance && t.active);
  const [key] = useState(() => crypto.randomUUID());
  const [v, setV] = useState({ type_id: own[0]?.id ?? "", days: "", note: "" });
  const [done, setDone] = useState<number | null>(null);
  const send = useSend(() => call<{ people: number }>("POST", "/leave/balances", { ...v, days: Number(v.days), key, ...target }), (r) => (r.people === 1 ? close() : setDone(r.people)));
  if (done !== null) return <Dialog title={title} onClose={close}><p>Done for {done} people. Your own balance was not changed.</p><Button look="main" onClick={close}>Close</Button></Dialog>;
  return (
    <Dialog title={title} onClose={close}><form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); send.mutate(); }}>
      {children}
      <div className="grid grid-cols-2 gap-4"><Select label="Leave type" required value={v.type_id} onChange={(e) => setV({ ...v, type_id: e.target.value })}>{own.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}</Select><Input label="Days" type="number" step={0.5} min={-366} max={366} required value={v.days} onChange={(e) => setV({ ...v, days: e.target.value })} help="With a minus, days are taken away." /></div>
      <Area label="Reason" required minLength={3} maxLength={500} value={v.note} onChange={(e) => setV({ ...v, note: e.target.value })} help="The employee can read this." />
      <Problem error={send.error} /><Button type="submit" look="main" busy={send.isPending} disabled={!ready || !Number(v.days)}>Save days</Button>
    </form></Dialog>
  );
}
