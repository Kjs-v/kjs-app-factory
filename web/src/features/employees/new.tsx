"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { call, useSend } from "@/shared/api";
import { Button, Head, Input, Panel, Problem } from "@/shared/ui";
import { today } from "@/shared/words";
import { WorkFields, type Work } from "./work";

export const EMPTY = { name: "", phone: "", email: "", department: "", job_title: "", joined_on: today() };
export type PersonForm = typeof EMPTY;

export function PersonFields({ value, onChange }: { value: PersonForm; onChange: (v: PersonForm) => void }) {
  const set = (k: keyof PersonForm) => (e: { target: { value: string } }) => onChange({ ...value, [k]: e.target.value });
  return (
    <>
      <Input label="Full name" required maxLength={120} value={value.name} onChange={set("name")} />
      <Input label="Email" type="email" help="Sign-in codes go here. Without one, give the person an activation code." value={value.email} onChange={set("email")} />
      <Input label="Phone" type="tel" maxLength={20} value={value.phone} onChange={set("phone")} />
      <Input label="Department" maxLength={80} value={value.department} onChange={set("department")} />
      <Input label="Job title" maxLength={80} value={value.job_title} onChange={set("job_title")} />
      <Input label="Joining date" type="date" required value={value.joined_on} onChange={set("joined_on")} />
    </>
  );
}

export function NewEmployee() {
  const router = useRouter();
  const [code, setCode] = useState("");
  const [person, setPerson] = useState(EMPTY);
  const [work, setWork] = useState<Work>({ site_id: "", shift_id: "", supervisor_id: null });
  const save = useSend(() => call<{ id: string }>("POST", "/employees", { employee_code: code, ...person, ...work }), (r) => router.push(`/employees/${r.id}`));
  return (
    <>
      <Head title="Add an employee" />
      <Panel className="p-5">
        <form className="grid gap-5 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
          <Input label="Employee ID" required maxLength={20} pattern="[A-Za-z0-9\/_\-]+" help="Can never be changed or used again." value={code} onChange={(e) => setCode(e.target.value)} />
          <PersonFields value={person} onChange={setPerson} />
          <WorkFields value={work} onChange={setWork} />
          <div className="flex flex-col gap-3 sm:col-span-2"><Problem error={save.error} /><div><Button type="submit" look="main" busy={save.isPending}>Add employee</Button></div></div>
        </form>
      </Panel>
    </>
  );
}
