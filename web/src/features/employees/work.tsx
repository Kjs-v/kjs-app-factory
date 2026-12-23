"use client";
import { useState } from "react";
import type { Employee, Page, Shift, Site } from "@api";
import { query, useGet } from "@/shared/api";
import { Field, Select } from "@/shared/ui";

export type Work = { site_id: string; shift_id: string; supervisor_id: string | null };

/** Site, shift and supervisor. Used when adding and when moving a person. */
export function WorkFields({ value, onChange, supervisorName }: { value: Work; onChange: (w: Work) => void; supervisorName?: string | null }) {
  const sites = useGet<Site[]>("/sites");
  const shifts = useGet<Shift[]>("/shifts");
  return (
    <>
      <Select label="Site" required value={value.site_id} onChange={(e) => onChange({ ...value, site_id: e.target.value })}>
        <option value="">Choose a site</option>{sites.data?.filter((s) => s.active).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
      </Select>
      <Select label="Shift" required value={value.shift_id} onChange={(e) => onChange({ ...value, shift_id: e.target.value })}>
        <option value="">Choose a shift</option>{shifts.data?.filter((s) => s.active).map((s) => <option key={s.id} value={s.id}>{s.name}, {s.start_time.slice(0, 5)} to {s.end_time.slice(0, 5)}</option>)}
      </Select>
      <PersonPicker label="Supervisor" chosen={value.supervisor_id} chosenName={supervisorName} onChange={(id) => onChange({ ...value, supervisor_id: id })} />
    </>
  );
}

function PersonPicker({ label, chosen, chosenName, onChange }: { label: string; chosen: string | null; chosenName?: string | null; onChange: (id: string | null) => void }) {
  const [text, setText] = useState(chosenName ?? "");
  const found = useGet<Page<Employee>>(text.trim().length > 1 && !chosen ? `/employees${query({ search: text, limit: 6 })}` : null);
  return (
    <Field label={label} help={chosen ? undefined : "Type a name or ID and choose from the list. Can stay empty."}>{(id) => (
      <div>
        <input id={id} value={text} autoComplete="off" className="min-h-11 w-full rounded-lg border border-line bg-surface px-3" onChange={(e) => { setText(e.target.value); onChange(null); }} />
        {!chosen && text.trim().length > 1 && (
          <ul className="mt-1 overflow-hidden rounded-lg border border-line">
            {found.data?.items.map((e) => <li key={e.id}><button type="button" className="min-h-11 w-full px-3 text-left hover:bg-ground" onClick={() => { setText(e.name); onChange(e.id); }}>{e.name} <span className="text-soft">{e.employee_code}</span></button></li>)}
            {found.data?.items.length === 0 && <li className="p-3 text-soft">Nobody found.</li>}
          </ul>
        )}
      </div>
    )}</Field>
  );
}
