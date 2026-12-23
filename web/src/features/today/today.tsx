"use client";
import clsx from "clsx";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { Attempt, PersonDay, Site, Summary } from "@api";
import { query, useGet, useList } from "@/shared/api";
import { Head, Input, Load, More, Panel, Select, Status, Table, Tag, useParam } from "@/shared/ui";
import { day as dayText, hours, label, time, today } from "@/shared/words";

const PARTS = [
  { key: "inside", text: "In now", fill: "bg-in" },
  { key: "done", text: "Finished or out", fill: "bg-brand-deep/45", filter: "present" },
  { key: "problem", text: "To check", fill: "bg-wait-fill", filter: "needs_review" },
  { key: "off", text: "Day off or leave", fill: "bg-calm/40", filter: "weekly_off" },
  { key: "not_in", text: "Not in yet", fill: "bg-line", filter: "not_in" },
];
function split(s: Summary): Record<string, number> {
  const c = (k: string) => s.counts[k] ?? 0;
  const inside = c("inside");
  const problem = c("needs_review") + c("punch_missing");
  const off = c("holiday") + c("weekly_off") + c("on_leave");
  const away = c("not_in") + c("absent");
  return { inside, problem, off, not_in: away, done: Math.max(0, s.total - inside - problem - off - away) };
}

export function Today() {
  const [site, setSite] = useParam("site");
  const [day, setDay] = useParam("day", today());
  const [status, setStatus] = useParam("status");
  const [search, setSearch] = useParam("q");
  const [typed, setTyped] = useState(search);
  useEffect(() => {
    if (typed === search) return;
    const t = setTimeout(() => setSearch(typed), 350);
    return () => clearTimeout(t);
  }, [typed, search, setSearch]);
  const now = day === today();
  const refresh = now ? 30_000 : undefined;
  const sites = useGet<Site[]>("/sites");
  const summary = useGet<Summary>(`/attendance/summary${query({ day, site_id: site })}`, { refresh });
  const people = useList<PersonDay>("/attendance/people", { day, site_id: site, status, search }, refresh);
  return (
    <>
      <Head title={now ? "Today" : dayText(day)} note={now ? `${dayText(day)}. Updates by itself every 30 seconds.` : undefined} />
      <Panel className="mb-6 p-5">
        <Load q={summary}>{(s) => {
          const parts = split(s);
          return (
            <>
              <p className="text-3xl font-semibold tracking-tight"><span className="text-in tabular-nums">{parts.inside}</span> of <span className="tabular-nums">{s.total}</span> people are in{now ? " now" : ""}</p>
              <div className="mt-4 flex h-4 gap-0.5 overflow-hidden rounded-md" aria-hidden>
                {PARTS.map((p) => (parts[p.key] ? <div key={p.key} className={p.fill} style={{ flexGrow: parts[p.key] }} /> : null))}
              </div>
              <ul className="mt-3 flex flex-wrap gap-x-6 gap-y-1">
                {PARTS.map((p) => <li key={p.key} className="flex items-center gap-2"><span className={clsx("size-3 rounded-sm", p.fill)} aria-hidden /><b className="tabular-nums">{parts[p.key]}</b> <span className="text-soft">{p.text}</span></li>)}
              </ul>
              {s.refused > 0 && <Refused day={day} site={site} people={s.refused} />}
            </>
          );
        }}</Load>
      </Panel>
      <Panel>
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-2 lg:grid-cols-4">
          <Input label="Search" type="search" placeholder="Name or employee ID" value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={60} />
          <Select label="Site" value={site} onChange={(e) => setSite(e.target.value)}>
            <option value="">All sites</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </Select>
          <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="">Everyone</option>{["inside", "not_in", "working", "present", "half_day", "needs_review", "punch_missing", "absent", "on_leave", "half_leave", "holiday", "weekly_off"].map((s) => <option key={s} value={s}>{label(s)}</option>)}
          </Select>
          <Input label="Day" type="date" value={day} max={today()} onChange={(e) => setDay(e.target.value)} />
        </div>
        <Load q={{ ...people, data: people.items }} empty={status || search || site ? "Nobody matches these filters." : "Nobody works on this day."}>{(items) => (
          <Table heads={["Employee", "Site", "Status", "In", "Out", "Worked", "Notes"]}>
            {items.map((p) => (
              <tr key={p.employee_id}>
                <td><Link href={`/employees/${p.employee_id}`} className="font-medium hover:underline">{p.name}</Link><div className="text-sm text-soft">{p.employee_code}</div></td>
                <td>{p.site_name}<div className="text-sm text-soft">{p.shift_name}</div></td>
                <td><Status value={p.flags.includes("inside") && p.status === "working" ? "inside" : p.status} /></td>
                <td>{time(p.first_in)}</td><td>{time(p.last_out)}</td><td>{p.worked_minutes ? hours(p.worked_minutes) : "–"}</td>
                <td className="text-sm text-soft">{p.flags.filter((f) => f !== "inside").map(label).join(", ")}</td>
              </tr>
            ))}
          </Table>
        )}</Load>
        <More q={people} />
      </Panel>
    </>
  );
}

function Refused({ day, site, people }: { day: string; site: string; people: number }) {
  const [open, setOpen] = useState(false);
  const list = useList<Attempt>("/punches/refused", { day, site_id: site });
  return (
    <details className="mt-4 border-t border-line pt-3" open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary className="min-h-9 cursor-pointer font-medium text-stop">{people} {people === 1 ? "person was" : "people were"} refused at least once</summary>
      <Load q={{ ...list, data: list.items }} empty="Nobody.">{(items) => (
        <Table heads={["Time", "Employee", "Site", "Why", "Distance"]}>
          {items.map((a) => <tr key={a.id}><td>{time(a.at)}</td><td>{a.name} <span className="text-soft">{a.employee_code}</span></td><td>{a.site_name ?? "–"}</td><td><Tag tone="stop">{label(a.code)}</Tag></td><td>{a.distance_m === null ? "–" : `${a.distance_m} m`}</td></tr>)}
        </Table>
      )}</Load>
      <More q={list} />
    </details>
  );
}
