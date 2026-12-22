"use client";
import { useState } from "react";
import type { LeaveBalance, LeaveEntry, LeaveRequest, LeaveType } from "@api";
import { useGet, useList, useMe } from "@/shared/api";
import { Button, Dialog, Load, More, Panel, Table, Tag } from "@/shared/ui";
import { day } from "@/shared/words";
import { GiveForm } from "./leave";
import { count, dates, HALF, paidText, STATE, steps } from "./words";

const KIND: Record<string, string> = { credit: "Given automatically", manual: "Given by hand", used: "Leave taken", returned: "Leave taken back", expired: "Expired at the end of the year" };

/** Balances and requests on a person's page. */
export function PersonLeave({ id, name, active }: { id: string; name: string; active: boolean }) {
  const me = useMe().data;
  const manage = active && me?.id !== id && (me?.permissions.includes("leave.manage") ?? false);
  const sums = useGet<LeaveBalance[]>(`/leave/balances/${id}`);
  const list = useList<LeaveRequest>(`/leave/requests/people/${id}`);
  const types = useGet<LeaveType[]>(manage ? "/leave/types" : null);
  const [open, setOpen] = useState<"history" | "give" | null>(null);
  return (
    <Panel className="mt-6">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4"><h2 className="font-semibold">Leave</h2><div className="flex gap-2"><Button small onClick={() => setOpen("history")}>Balance history</Button>{manage && <Button small disabled={!types.data} onClick={() => setOpen("give")}>Give or take days</Button>}</div></div>
      <Load q={sums}>{(b) => <ul className="flex flex-wrap gap-x-8 gap-y-3 border-b border-line p-4">{b.filter((x) => x.uses_balance).map((x) => <li key={x.type_id}><span className="text-sm text-soft">{x.name}</span><p className="text-xl font-semibold tabular-nums">{x.balance}<span className="text-sm font-normal text-soft"> left, {x.used_this_year} taken{x.waiting ? `, ${x.waiting} asked for` : ""}</span></p></li>)}</ul>}</Load>
      <Load q={{ ...list, data: list.items }} empty="No leave yet.">{(items) => (
        <Table heads={["Dates", "Leave", "Days", "State"]}>{items.map((r) => {
          const [text, tone] = STATE[r.state] ?? [r.state, "plain" as const];
          return <tr key={r.id}><td className="whitespace-nowrap">{dates(r)}{r.half && <div className="text-sm text-soft">{HALF[r.half]}</div>}</td><td>{r.type_name}</td><td>{count(r.days)}<div className="text-sm text-soft">{paidText(r)}</div></td><td><Tag tone={tone}>{text}</Tag> {r.cancel_from && <Tag tone="wait">Wants to take it back</Tag>}<div className="mt-1 text-sm text-soft">{steps(r).join(". ")}</div></td></tr>;
        })}</Table>
      )}</Load>
      <More q={list} />
      {open === "history" && <History id={id} name={name} close={() => setOpen(null)} />}
      {open === "give" && <GiveForm title={`Days for ${name}`} types={types.data ?? []} target={{ employee_id: id }} close={() => setOpen(null)} />}
    </Panel>
  );
}
function History({ id, name, close }: { id: string; name: string; close: () => void }) {
  const q = useList<LeaveEntry>(`/leave/balances/${id}/history`);
  return (
    <Dialog title={`Balance history of ${name}`} onClose={close}>
      <Load q={{ ...q, data: q.items }} empty="Nothing yet.">{(items) => <ul className="flex flex-col">{items.map((e) => (
        <li key={`${e.created_at}${e.type_name}${e.kind}${e.days}`} className="flex justify-between gap-4 border-b border-line py-3 last:border-0"><div><b>{e.type_name}</b>, {KIND[e.kind] ?? e.kind}<div className="text-sm text-soft">{day(e.day)} {e.day.slice(0, 4)}{e.by && `, ${e.by}`}{e.note && `: ${e.note}`}</div></div><b className="whitespace-nowrap tabular-nums">{e.days > 0 ? "+" : ""}{e.days}</b></li>
      ))}</ul>}</Load>
      <More q={q} />
    </Dialog>
  );
}
