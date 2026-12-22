"use client";
import type { AuditRow } from "@api";
import { useList } from "@/shared/api";
import { Head, Load, More, Panel, Select, Table, useParam } from "@/shared/ui";
import { when } from "@/shared/words";

const KINDS = { employee: "Employees", punch: "Punches", correction: "Corrections", site: "Sites", shift: "Shifts", holiday: "Holidays", role: "Roles", setting: "Settings", month: "Month locks", report: "Reports", import: "Imports" };
const text = (v: unknown) => (v === null || v === undefined || v === "" ? "empty" : typeof v === "object" ? JSON.stringify(v) : String(v));

function Changes({ row }: { row: AuditRow }) {
  const keys = Object.keys(row.after ?? row.before ?? {}).filter((k) => text(row.before?.[k]) !== text(row.after?.[k]) && !(row.before === null && text(row.after?.[k]) === "empty"));
  return <ul className="text-sm text-soft">{keys.slice(0, 12).map((k) => <li key={k} className="break-words"><b className="font-medium">{k.replaceAll("_", " ")}</b>: {row.before && `${text(row.before[k])} → `}{text(row.after?.[k])}</li>)}</ul>;
}
export function Audit() {
  const [kind, setKind] = useParam("kind");
  const list = useList<AuditRow>("/audit", { entity: kind });
  return (
    <>
      <Head title="Audit log" note="Who changed what. Nobody can edit or delete these lines." />
      <Panel>
        <div className="max-w-xs p-4"><Select label="About" value={kind} onChange={(e) => setKind(e.target.value)}><option value="">Everything</option>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</Select></div>
        <Load q={{ ...list, data: list.items }} empty="Nothing yet.">{(rows) => <Table heads={["When", "Who", "What", "Details"]}>{rows.map((r) => <tr key={r.id} className="align-top"><td className="whitespace-nowrap">{when(r.at)}</td><td>{r.actor ?? "The system"}</td><td className="whitespace-nowrap">{r.action.replaceAll(/[._]/g, " ")}</td><td><Changes row={r} /></td></tr>)}</Table>}</Load>
        <More q={list} />
      </Panel>
    </>
  );
}
