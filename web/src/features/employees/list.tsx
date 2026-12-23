"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import type { Employee, Site } from "@api";
import { useGet, useList, useMe } from "@/shared/api";
import { Head, Input, LinkButton, Load, More, Panel, Select, Status, Table, useParam } from "@/shared/ui";

export function EmployeeList() {
  const [search, setSearch] = useParam("q");
  const [typed, setTyped] = useState(search);
  useEffect(() => {
    if (typed === search) return;
    const t = setTimeout(() => setSearch(typed), 350);
    return () => clearTimeout(t);
  }, [typed, search, setSearch]);
  const [site, setSite] = useParam("site");
  const [status, setStatus] = useParam("status");
  const sites = useGet<Site[]>("/sites");
  const list = useList<Employee>("/employees", { search, site_id: site, status });
  const manage = useMe().data?.permissions.includes("employees.manage");
  return (
    <>
      <Head title="Employees">{manage && <><LinkButton href="/employees/import">Import a file</LinkButton><LinkButton href="/employees/new" look="main">Add an employee</LinkButton></>}</Head>
      <Panel>
        <div className="grid gap-3 border-b border-line p-4 sm:grid-cols-3">
          <Input label="Search" type="search" placeholder="Name or employee ID" value={typed} onChange={(e) => setTyped(e.target.value)} maxLength={60} />
          <Select label="Site" value={site} onChange={(e) => setSite(e.target.value)}><option value="">All sites</option>{sites.data?.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</Select>
          <Select label="Status" value={status} onChange={(e) => setStatus(e.target.value)}><option value="">Everyone who works here</option><option value="active">Active</option><option value="invited">Not signed in yet</option><option value="left">Left</option></Select>
        </div>
        <Load q={{ ...list, data: list.items }} empty={search || site || status ? "Nobody matches these filters." : "No employees yet. Add one, or import a file."}>{(items) => (
          <Table heads={["Employee", "Department", "Site", "Shift", "Supervisor", "Face photo", "Status"]}>
            {items.map((e) => (
              <tr key={e.id}>
                <td><Link href={`/employees/${e.id}`} className="font-medium hover:underline">{e.name}</Link><div className="text-sm text-soft">{e.employee_code}</div></td>
                <td>{e.department || "–"}</td><td>{e.site_name ?? "–"}</td><td>{e.shift_name ?? "–"}</td><td>{e.supervisor_name ?? "–"}</td>
                <td><Status value={e.face_state} /></td><td><Status value={e.status} /></td>
              </tr>
            ))}
          </Table>
        )}</Load>
        <More q={list} />
      </Panel>
    </>
  );
}
