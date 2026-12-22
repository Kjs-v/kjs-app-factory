"use client";
import { useState } from "react";
import type { SiteMonth } from "@api";
import { call, useGet, useSend } from "@/shared/api";
import { Area, Button, Dialog, Head, Load, Panel, Problem, Table, Tag, useParam } from "@/shared/ui";
import { monthName, shiftMonth, today } from "@/shared/words";

export function Months() {
  const last = shiftMonth(today().slice(0, 7), -1);
  const [month, setMonth] = useParam("month", last);
  const q = useGet<SiteMonth[]>(`/months/${month}`);
  const [ask, setAsk] = useState<{ sites: SiteMonth[]; lock: boolean } | null>(null);
  const open = q.data?.filter((s) => !s.locked) ?? [];
  return (
    <>
      <Head title="Month lock" note="Lock a month when salaries are done. After that its days can't change, not even by a late punch." >
        {open.length > 1 && <Button look="main" onClick={() => setAsk({ sites: open, lock: true })}>Lock all {open.length} sites</Button>}
      </Head>
      <Panel>
        <div className="flex items-center justify-between border-b border-line p-4"><Button small onClick={() => setMonth(shiftMonth(month, -1))}>Earlier</Button><h2 className="font-semibold">{monthName(month)}</h2><Button small disabled={month >= last} onClick={() => setMonth(shiftMonth(month, 1))}>Later</Button></div>
        <Load q={q} empty="No sites yet.">{(sites) => (
          <Table heads={["Site", "Days with a problem", "State", ""]}>{sites.map((s) => (
            <tr key={s.site_id}><td className="font-medium">{s.site_name}</td><td>{s.problems}</td><td>{s.locked ? <Tag tone="in">Locked by {s.locked_by}</Tag> : <Tag>Open</Tag>}</td><td className="text-right"><Button small look={s.locked ? "danger" : "plain"} onClick={() => setAsk({ sites: [s], lock: !s.locked })}>{s.locked ? "Unlock" : "Lock"}<span className="sr-only"> {s.site_name}</span></Button></td></tr>
          ))}</Table>
        )}</Load>
      </Panel>
      {ask && <Confirm month={month} {...ask} close={() => setAsk(null)} />}
    </>
  );
}
function Confirm({ month, sites, lock, close }: { month: string; sites: SiteMonth[]; lock: boolean; close: () => void }) {
  const [reason, setReason] = useState("");
  const send = useSend(() => call("POST", "/months", { month: `${month}-01`, site_ids: sites.map((s) => s.site_id), lock, reason }), close);
  const problems = sites.reduce((n, s) => n + s.problems, 0);
  const verb = lock ? "Lock" : "Unlock";
  return (
    <Dialog title={`${verb} ${monthName(month)} for ${sites.length === 1 ? sites[0]?.site_name : `${sites.length} sites`}?`} onClose={close}>
      {lock && problems > 0 && <p className="rounded-lg bg-wait-tint px-4 py-3 text-wait">{problems} days still have a problem, for example a missing punch. After locking they stay like this.</p>}
      <Area label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} help="Kept in the audit log." />
      <Problem error={send.error} /><Button look={lock ? "main" : "danger"} busy={send.isPending} disabled={reason.trim().length < 3} onClick={() => send.mutate()}>{verb}</Button>
    </Dialog>
  );
}
