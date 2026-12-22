"use client";
import { useState } from "react";
import type { LeaveRequest } from "@api";
import { call, useList, useMe, useSend } from "@/shared/api";
import { Area, Button, Dialog, Load, More, Panel, Problem, Select, Tag } from "@/shared/ui";
import { when } from "@/shared/words";
import { count, dates, HALF, steps } from "./words";

/** The Leave tab under Approvals. */
export function WaitingLeave() {
  const hr = useMe().data?.permissions.includes("leave.approve_hr") ?? false;
  const mine = useList<LeaveRequest>("/leave/requests/waiting", {}, 60_000);
  return (
    <div className="flex flex-col gap-6">
      <Panel>
        <Load q={{ ...mine, data: mine.items }} empty="No leave waits for you.">{(items) => items.map((r) => <Item key={r.id} r={r} />)}</Load>
        <More q={mine} />
      </Panel>
      {hr && <WithSupervisor />}
    </div>
  );
}
function WithSupervisor() {
  const q = useList<LeaveRequest>("/leave/requests/waiting", { with_supervisor: "true" });
  if (!q.items?.length) return null;
  return (
    <section>
      <h2 className="mb-1 text-lg font-semibold">Waiting for the supervisor</h2>
      <p className="mb-3 text-soft">Decide here only when the supervisor is away. You have to write why.</p>
      <Panel>{q.items.map((r) => <Item key={r.id} r={r} standIn />)}<More q={q} /></Panel>
    </section>
  );
}

function Item({ r, standIn }: { r: LeaveRequest; standIn?: boolean }) {
  const short = r.state === "hr" && r.available != null ? Math.max(0, r.days - Math.max(0, r.available)) : 0;
  return (
    <article className="flex flex-wrap items-start gap-5 border-b border-line p-5 last:border-0">
      <div className="min-w-60 flex-1">
        <h2 className="text-lg font-semibold">{r.name} <span className="font-normal text-soft">{r.employee_code}{r.site_name && `, ${r.site_name}`}</span></h2>
        {r.cancel_from ? <p>Wants to take back the approved leave <b>{dates(r)}</b>{r.cancel_from !== r.start_day && <>, from <b>{dates({ start_day: r.cancel_from, end_day: r.cancel_from })}</b> on</>}</p>
          : <p>{r.type_name}: <b>{dates(r)}</b>, {count(r.days)}{r.half && `, ${HALF[r.half]?.toLowerCase()}`}</p>}
        {r.available != null && !r.cancel_from && <p className="text-soft">Balance: {count(r.available)}{r.available < r.days && <> <Tag tone="wait">{count(r.days - Math.max(0, r.available))} more than the balance</Tag></>}</p>}
        <p className="mt-2 border-l-2 border-line pl-3">{r.reason}</p>
        <p className="mt-2 text-sm text-soft">Asked {when(r.created_at)}. {standIn && `Supervisor: ${r.supervisor_name ?? "none"}. `}{steps(r).join(". ")}</p>
      </div>
      <Decide r={r} short={r.cancel_from ? 0 : short} standIn={standIn} />
    </article>
  );
}

function Decide({ r, short, standIn }: { r: LeaveRequest; short: number; standIn?: boolean }) {
  const [asking, setAsking] = useState<"yes" | "no" | null>(null);
  const [note, setNote] = useState("");
  const [extra, setExtra] = useState("");
  const send = useSend((approve: boolean) => call("POST", `/leave/requests/${r.id}/decision`, { approve, note, step: r.cancel_from ? "cancel" : r.state, extra_as: approve && extra ? extra : null }), () => setAsking(null));
  const question = short > 0 || standIn;
  const no = asking === "no";
  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-2">
        <Button look="main" busy={send.isPending && !asking} onClick={() => (question ? setAsking("yes") : send.mutate(true))}>Approve</Button>
        <Button look="danger" onClick={() => setAsking("no")}>Reject</Button>
      </div>
      {!asking && <Problem error={send.error} />}
      {asking && (
        <Dialog title={no ? `Reject for ${r.name}?` : `Approve for ${r.name}`} onClose={() => { setAsking(null); send.reset(); }}>
          {!no && short > 0 && <Select label={`${count(short)} more than the balance`} value={extra} onChange={(e) => setExtra(e.target.value)} help="Unpaid: these days are marked as unpaid. In advance: they are paid and the balance goes below zero."><option value="">Choose what happens</option><option value="unpaid">Unpaid</option><option value="advance">Paid in advance</option></Select>}
          {(no || standIn) && <Area label={no ? "Reason" : "Why do you decide instead of the supervisor?"} help={`${r.name} will see this.`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} />}
          <Problem error={send.error} />
          <Button look={no ? "danger" : "main"} busy={send.isPending} disabled={((no || standIn) && note.trim().length < 3) || (!no && short > 0 && !extra)} onClick={() => send.mutate(!no)}>{no ? "Reject" : "Approve"}</Button>
        </Dialog>
      )}
    </div>
  );
}
