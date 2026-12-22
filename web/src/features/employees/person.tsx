"use client";
import { useState } from "react";
import type { DayDetail, Employee, Grant, Month, Role, Site } from "@api";
import { call, useGet, useMe, useSend } from "@/shared/api";
import { Area, Button, Dialog, Head, Input, Load, Panel, Problem, Select, Status, Table, Tag, useParam } from "@/shared/ui";
import { day, hours, label, monthName, shiftMonth, time, today, when } from "@/shared/words";
import { PersonLeave } from "../leave/person";
import { PersonFields } from "./new";
import { WorkFields, type Work } from "./work";

type Open = "edit" | "move" | "leave" | "code" | "punch" | "roles" | null;

export function Person({ id }: { id: string }) {
  const q = useGet<Employee>(`/employees/${id}`);
  const me = useMe().data;
  const can = (p: string) => me?.permissions.includes(p) ?? false;
  const [open, setOpen] = useState<Open>(null);
  const close = () => setOpen(null);
  return (
    <Load q={q}>{(e) => {
      const other = e.id !== me?.id && e.status !== "left";
      return (
        <>
          <Head title={e.name} note={<>{e.employee_code}{e.job_title && `, ${e.job_title}`}{e.department && `, ${e.department}`} <Status value={e.status} /></>}>
            {other && can("attendance.assist") && <Button onClick={() => setOpen("punch")}>Punch for this person</Button>}
            {other && can("employees.codes") && <Button onClick={() => setOpen("code")}>Activation code</Button>}
            {e.status !== "left" && can("employees.manage") && <Button onClick={() => setOpen("edit")}>Edit</Button>}
          </Head>
          <div className="grid items-start gap-6 lg:grid-cols-[1fr_18rem]">
            {can("attendance.view") ? <Attendance id={id} /> : <div />}
            <Panel className="p-5">
              <dl className="grid gap-3 [&_dd]:font-medium [&_dt]:text-sm [&_dt]:text-soft">
                <div><dt>Site</dt><dd>{e.site_name ?? "–"}</dd></div><div><dt>Shift</dt><dd>{e.shift_name ?? "–"}</dd></div>
                <div><dt>Supervisor</dt><dd>{e.supervisor_name ?? "–"}</dd></div><div><dt>Email</dt><dd className="break-all">{e.email ?? "–"}</dd></div>
                <div><dt>Phone</dt><dd>{e.phone ?? "–"}</dd></div><div><dt>Joined</dt><dd>{day(e.joined_on)} {e.joined_on.slice(0, 4)}</dd></div>
                {e.left_on && <div><dt>Last day</dt><dd>{day(e.left_on)} {e.left_on.slice(0, 4)}</dd></div>}
                <div><dt>Face photo</dt><dd><Status value={e.face_state} /></dd></div>
              </dl>
              {other && (
                <div className="mt-5 flex flex-col gap-2 border-t border-line pt-4">
                  {can("employees.manage") && <Button onClick={() => setOpen("move")}>Change site, shift or supervisor</Button>}
                  {can("roles.manage") && <Button onClick={() => setOpen("roles")}>Roles</Button>}
                  {can("employees.manage") && <Button look="danger" onClick={() => setOpen("leave")}>{e.left_on ? "Change the last day" : "This person is leaving"}</Button>}
                </div>
              )}
              {e.status === "left" && can("employees.manage") && <div className="mt-5 border-t border-line pt-4"><Button onClick={() => setOpen("leave")}>Change the last day</Button></div>}
            </Panel>
          </div>
          {(can("leave.decide") || can("leave.approve_hr")) && <PersonLeave id={id} name={e.name} active={e.status !== "left"} />}
          {open === "edit" && <Edit e={e} close={close} />}{open === "move" && <Move e={e} close={close} />}{open === "leave" && <Leave e={e} close={close} />}
          {open === "code" && <Code e={e} close={close} />}{open === "punch" && <Assist e={e} close={close} />}{open === "roles" && <Roles e={e} close={close} />}
        </>
      );
    }}</Load>
  );
}

function Attendance({ id }: { id: string }) {
  const [month, setMonth] = useParam("month", today().slice(0, 7));
  const [shown, setShown] = useState<string | null>(null);
  const q = useGet<Month>(`/attendance/people/${id}?month=${month}`);
  return (
    <Panel>
      <div className="flex items-center justify-between border-b border-line p-4">
        <Button small onClick={() => setMonth(shiftMonth(month, -1))}>Earlier</Button><h2 className="font-semibold">{monthName(month)}</h2>
        <Button small disabled={month >= today().slice(0, 7)} onClick={() => setMonth(shiftMonth(month, 1))}>Later</Button>
      </div>
      <Load q={q}>{(m) => m.days.length === 0 ? <p className="p-5 text-soft">Nothing recorded in this month.</p> : (
        <Table heads={["Day", "Status", "In", "Out", "Worked", ""]}>
          {m.days.map((d) => <tr key={d.day}><td className="whitespace-nowrap">{day(d.day)}</td><td><Status value={d.status} /></td><td>{time(d.first_in)}</td><td>{time(d.last_out)}</td><td>{d.worked_minutes ? hours(d.worked_minutes) : "–"}</td><td><Button small look="quiet" onClick={() => setShown(d.day)}>Punches</Button></td></tr>)}
        </Table>
      )}</Load>
      {shown && <DayPunches id={id} date={shown} close={() => setShown(null)} />}
    </Panel>
  );
}
function DayPunches({ id, date, close }: { id: string; date: string; close: () => void }) {
  const q = useGet<DayDetail>(`/attendance/people/${id}/${date}`);
  return (
    <Dialog title={day(date)} onClose={close}>
      <Load q={q}>{(d) => d.punches.length === 0 ? <p className="text-soft">No punches on this day.</p> : <ul className="flex flex-col gap-4">{d.punches.map((p) => (
        <li key={p.id} className="border-b border-line pb-4 last:border-0 last:pb-0">
          <p className="flex flex-wrap items-center gap-2"><b>{p.kind === "in" ? "In" : "Out"} {time(p.at)}</b>{p.state !== "ok" && <Status value={p.state} />}{p.distance_m !== null && <span className="text-soft">{p.distance_m} m from the middle</span>}</p>
          {p.entered_by && <p className="text-soft">{p.source === "correction" ? "Correction approved by" : "Punched by"} {p.entered_by}: {p.reason}</p>}
          {p.note && <p className="text-soft">Decision: {p.note}</p>}
          {p.flags.length > 0 && <div className="mt-1 flex flex-wrap gap-1.5">{p.flags.map((f) => <Tag key={f} tone="wait">{label(f)}</Tag>)}</div>}
        </li>))}</ul>}</Load>
    </Dialog>
  );
}

type P = { e: Employee; close: () => void };
function Edit({ e, close }: P) {
  const [v, setV] = useState({ name: e.name, phone: e.phone ?? "", email: e.email ?? "", department: e.department, job_title: e.job_title, joined_on: e.joined_on });
  const save = useSend(() => call("PUT", `/employees/${e.id}`, v), close);
  return <Dialog title="Edit employee" onClose={close}><form className="flex flex-col gap-4" onSubmit={(x) => { x.preventDefault(); save.mutate(); }}><PersonFields value={v} onChange={setV} /><Problem error={save.error} /><Button type="submit" look="main" busy={save.isPending}>Save</Button></form></Dialog>;
}
function Move({ e, close }: P) {
  const [work, setWork] = useState<Work>({ site_id: e.site_id ?? "", shift_id: e.shift_id ?? "", supervisor_id: e.supervisor_id ?? null });
  const [from, setFrom] = useState(today());
  const save = useSend(() => call("POST", `/employees/${e.id}/move`, { ...work, from_date: from }), close);
  return (
    <Dialog title="Change site, shift or supervisor" onClose={close}><form className="flex flex-col gap-4" onSubmit={(x) => { x.preventDefault(); save.mutate(); }}>
      <WorkFields value={work} onChange={setWork} supervisorName={e.supervisor_name} />
      <Input label="From" type="date" required value={from} onChange={(x) => setFrom(x.target.value)} help="Days before this date keep the old values." />
      <Problem error={save.error} /><Button type="submit" look="main" busy={save.isPending}>Save</Button>
    </form></Dialog>
  );
}
function Leave({ e, close }: P) {
  const [on, setOn] = useState(e.left_on ?? today());
  const save = useSend((last: string | null) => call("POST", `/employees/${e.id}/leave`, { left_on: last }), close);
  return (
    <Dialog title={`${e.name} is leaving`} onClose={close}>
      <p>After this day {e.name} can&apos;t sign in or punch, and the face photo is deleted. The attendance stays. Moves planned for later are removed.</p>
      <Input label="Last working day" type="date" value={on} onChange={(x) => setOn(x.target.value)} />
      <Problem error={save.error} /><Button look="danger" busy={save.isPending} disabled={!on} onClick={() => save.mutate(on)}>Save the last day</Button>
      {e.left_on && <><p className="text-soft">Was it a mistake? {e.name} can then sign in again, but has to add the face photo again. Check the site, shift and supervisor afterwards.</p><Button disabled={save.isPending} onClick={() => save.mutate(null)}>{e.name} is not leaving</Button></>}
    </Dialog>
  );
}
function Code({ e, close }: P) {
  const make = useSend(() => call<{ code: string; expires_at: string }>("POST", `/employees/${e.id}/activation-code`));
  return (
    <Dialog title="Activation code" onClose={close}>
      {make.data ? <><p className="rounded-lg bg-brand-tint p-4 text-center text-3xl font-semibold tracking-[0.15em]">{make.data.code}</p><p className="text-soft">Works once, until {when(make.data.expires_at)}. It is not shown again.</p></>
        : <><p>{e.name} can sign in with this code instead of an email. Give it only to {e.name} in person: whoever has it can sign in. An older code stops working.</p><Problem error={make.error} /><Button look="main" busy={make.isPending} onClick={() => make.mutate()}>Create the code</Button></>}
    </Dialog>
  );
}
function Assist({ e, close }: P) {
  const [kind, setKind] = useState("in");
  const [reason, setReason] = useState("");
  const [event] = useState(() => crypto.randomUUID());
  const send = useSend(() => call("POST", "/punches/assisted", { client_event_id: event, employee_id: e.id, kind, reason }), close);
  return (
    <Dialog title={`Punch for ${e.name}`} onClose={close}><form className="flex flex-col gap-4" onSubmit={(x) => { x.preventDefault(); send.mutate(); }}>
      <p className="text-soft">For a missing or broken phone. The time is now, and it is shown as punched by you.</p>
      <Select label="Punch" value={kind} onChange={(x) => setKind(x.target.value)}><option value="in">In</option><option value="out">Out</option></Select>
      <Area label="Reason" required minLength={3} maxLength={300} value={reason} onChange={(x) => setReason(x.target.value)} />
      <Problem error={send.error} /><Button type="submit" look="main" busy={send.isPending}>Punch {kind} now</Button>
    </form></Dialog>
  );
}
function Roles({ e, close }: P) {
  const q = useGet<Grant[]>(`/employees/${e.id}/roles`);
  return <Dialog title={`Roles of ${e.name}`} onClose={close}><Load q={q}>{(g) => <RoleForm e={e} close={close} first={g} />}</Load></Dialog>;
}
function RoleForm({ e, close, first }: P & { first: Grant[] }) {
  const roles = useGet<Role[]>("/roles");
  const sites = useGet<Site[]>("/sites");
  const [rows, setRows] = useState(first.map((g) => ({ role_id: g.role_id, scope: g.scope as string, site_id: g.site_id ?? null })));
  const set = (i: number, v: object) => setRows(rows.map((r, n) => (n === i ? { ...r, ...v } : r)));
  const save = useSend(() => call("PUT", `/employees/${e.id}/roles`, rows), close);
  return (
    <>
      <p className="text-soft">Without a role a person only sees their own attendance.</p>
      {rows.map((r, i) => (
        <div key={i} className="grid grid-cols-2 gap-3 border-b border-line pb-4">
          <Select label="Role" value={r.role_id} onChange={(x) => set(i, { role_id: x.target.value })}><option value="">Choose</option>{roles.data?.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}</Select>
          <Select label="For whom" value={r.scope} onChange={(x) => set(i, { scope: x.target.value, site_id: null })}><option value="team">Their team</option><option value="site">One site</option><option value="all">Everybody</option></Select>
          {r.scope === "site" && <Select label="Site" value={r.site_id ?? ""} onChange={(x) => set(i, { site_id: x.target.value || null })}><option value="">Choose</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>}
          <Button small look="danger" className="self-end" onClick={() => setRows(rows.filter((_, n) => n !== i))}>Remove</Button>
        </div>
      ))}
      <Button onClick={() => setRows([...rows, { role_id: "", scope: "team", site_id: null }])}>Add a role</Button>
      <Problem error={save.error} />
      <Button look="main" busy={save.isPending} disabled={rows.some((r) => !r.role_id || (r.scope === "site" && !r.site_id))} onClick={() => save.mutate()}>Save roles</Button>
    </>
  );
}
