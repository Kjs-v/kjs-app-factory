"use client";
import { useState } from "react";
import type { ImportResult } from "@api";
import { call, useSend } from "@/shared/api";
import { Button, Head, Input, LinkButton, Panel, Problem, Table } from "@/shared/ui";

const COLUMNS = "employee_code,name,phone,email,department,job_title,joined_on,site_code,shift,supervisor_code";
const TEMPLATE = `data:text/csv;charset=utf-8,${encodeURIComponent(`${COLUMNS}\nE2001,Example Person,9000000000,example@example.com,Stores,Helper,2026-12-01,HO,General,SUP1\n`)}`;

export function Import() {
  const [result, setResult] = useState<ImportResult | null>(null);
  const check = useSend((file: File) => {
    const form = new FormData();
    form.append("file", file);
    return call<ImportResult>("POST", "/employees/imports", form);
  }, setResult);
  const save = useSend(() => call<ImportResult>("POST", `/employees/imports/${result!.id}/save`), setResult);
  const c = result?.counts;
  const change = (c?.new ?? 0) + (c?.changed ?? 0);
  return (
    <>
      <Head title="Import employees" note="Nothing is saved until you have seen what will change."><a href={TEMPLATE} download="employees.csv" className="inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-4 font-medium hover:border-soft">Get an example file</a></Head>
      {result?.state === "saved" ? (
        <Panel className="flex flex-col items-start gap-4 p-5"><p className="text-lg font-semibold">Saved: {c?.new} new and {c?.changed} changed.</p><LinkButton href="/employees" look="main">See employees</LinkButton></Panel>
      ) : (
        <Panel className="flex flex-col gap-5 p-5">
          <Input label="CSV file" type="file" accept=".csv,text/csv" help="In Excel: Save As, then CSV UTF-8. Dates like 2026-12-31. A column you leave out changes nothing; an empty cell empties the value." onChange={(e) => { const f = e.target.files?.[0]; setResult(null); if (f) check.mutate(f); }} />
          <Problem error={check.error ?? save.error} />
          {check.isPending && <p role="status" className="text-soft">Checking the file</p>}
          {result && c && (
            <>
              <p className="text-lg"><b>{c.new}</b> new, <b>{c.changed}</b> changed, <b>{c.same}</b> without a change, <b className={c.rejected ? "text-stop" : ""}>{c.rejected}</b> rejected</p>
              {result.rejected.length > 0 && <Table heads={["Line", "Employee ID", "Name", "Why it was rejected"]}>{result.rejected.slice(0, 200).map((r) => <tr key={String(r.line)}><td>{String(r.line)}</td><td>{String(r.employee_code)}</td><td>{String(r.name)}</td><td>{String(r.reason)}</td></tr>)}</Table>}
              {result.sample.length > 0 && <Table heads={["", "Employee ID", "Name", "Site", "Shift", "Supervisor", "Will be emptied"]}>{result.sample.slice(0, 20).map((r) => <tr key={String(r.employee_code)}><td>{r.change === "new" ? "New" : "Changed"}</td><td>{String(r.employee_code)}</td><td>{String(r.name)}</td><td>{String(r.site_code)}</td><td>{String(r.shift)}</td><td>{r.supervisor_code ? String(r.supervisor_code) : "–"}</td><td className="text-stop">{(r.clears as string[] | undefined)?.join(", ").replaceAll("_", " ")}</td></tr>)}</Table>}
              <div><Button look="main" busy={save.isPending} disabled={change === 0} onClick={() => save.mutate()}>{change === 0 ? "Nothing to save" : `Save ${change} people`}{(c.rejected ?? 0) > 0 && change > 0 ? ", skip the rejected" : ""}</Button></div>
            </>
          )}
        </Panel>
      )}
    </>
  );
}
