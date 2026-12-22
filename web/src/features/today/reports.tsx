"use client";
import { useState } from "react";
import type { Report, Site } from "@api";
import { call, useGet, useSend } from "@/shared/api";
import { Button, Head, Input, Load, Panel, Problem, Select, Status, Table } from "@/shared/ui";
import { monthName, today, when } from "@/shared/words";

export function Reports() {
  const [month, setMonth] = useState(today().slice(0, 7));
  const [site, setSite] = useState("");
  const sites = useGet<Site[]>("/sites");
  const list = useGet<Report[]>("/reports", { refresh: 4000 });
  const ask = useSend(() => call("POST", "/reports", { month: `${month}-01`, site_id: site || null }));
  return (
    <>
      <Head title="Reports" note="One Excel file for the month: every person, every day, with totals and hours. It is made in the background." />
      <Panel className="mb-6 p-5">
        <form className="grid items-end gap-4 sm:grid-cols-[1fr_1fr_auto]" onSubmit={(e) => { e.preventDefault(); ask.mutate(); }}>
          <Input label="Month" type="month" required max={today().slice(0, 7)} value={month} onChange={(e) => setMonth(e.target.value)} />
          <Select label="Site" value={site} onChange={(e) => setSite(e.target.value)}><option value="">All sites</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
          <Button type="submit" look="main" busy={ask.isPending}>Make the report</Button>
        </form>
        <div className="mt-3"><Problem error={ask.error} /></div>
      </Panel>
      <Panel>
        <Load q={list} empty="Your reports appear here and stay for 7 days.">{(rows) => (
          <Table heads={["Month", "Site", "Asked", "State", ""]}>{rows.map((r) => (
            <tr key={r.id}><td>{monthName(String(r.filters.month))}</td><td>{r.filters.site_id ? sites.data?.find((s) => s.id === r.filters.site_id)?.name ?? "One site" : "All sites"}</td><td>{when(r.created_at)}</td><td><Status value={r.state} /></td>
              <td>{r.state === "ready" && <a className="inline-flex min-h-9 items-center rounded-lg px-3 text-sm font-medium text-brand hover:bg-brand-tint" href={`/api/v1/reports/${r.id}/file`}>Download</a>}</td></tr>
          ))}</Table>
        )}</Load>
      </Panel>
    </>
  );
}
