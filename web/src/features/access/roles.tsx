"use client";
import { useState } from "react";
import type { Permission, Role } from "@api";
import { call, useGet, useSend } from "@/shared/api";
import { Button, Check, Dialog, Head, Input, Load, Panel, Problem, Table } from "@/shared/ui";

export function Roles() {
  const roles = useGet<Role[]>("/roles");
  const [open, setOpen] = useState<Role | "new" | null>(null);
  return (
    <>
      <Head title="Roles" note="A role is a list of things a person may do. Give roles to people on their own page, for their team, one site or everybody."><Button look="main" onClick={() => setOpen("new")}>Add a role</Button></Head>
      <Panel><Load q={roles} empty="No roles yet.">{(rows) => <Table heads={["Role", "May do", "People", ""]}>{rows.map((r) => <tr key={r.id}><td className="font-medium">{r.name}</td><td>{r.permissions.length} things</td><td>{r.people}</td><td className="text-right"><Button small onClick={() => setOpen(r)}>Change<span className="sr-only"> {r.name}</span></Button></td></tr>)}</Table>}</Load></Panel>
      {open && <Form role={open === "new" ? null : open} close={() => setOpen(null)} />}
    </>
  );
}
function Form({ role, close }: { role: Role | null; close: () => void }) {
  const all = useGet<Permission[]>("/permissions");
  const [name, setName] = useState(role?.name ?? "");
  const [has, setHas] = useState(role?.permissions ?? []);
  const save = useSend(() => call(role ? "PUT" : "POST", role ? `/roles/${role.id}` : "/roles", { name, permissions: has }), close);
  const remove = useSend(() => call("DELETE", `/roles/${role!.id}`), close);
  return (
    <Dialog title={role ? `Change ${role.name}` : "Add a role"} onClose={close}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); save.mutate(); }}>
        <Input label="Name" required minLength={2} maxLength={40} value={name} onChange={(e) => setName(e.target.value)} />
        <Load q={all}>{(list) => <fieldset><legend className="font-medium">May do</legend>{list.map((p) => <Check key={p.key} checked={has.includes(p.key)} onChange={(e) => setHas(e.target.checked ? [...has, p.key] : has.filter((x) => x !== p.key))} label={<>{p.label}{p.all_only && <span className="text-sm text-soft"> (only when the role is for everybody)</span>}</>} />)}</fieldset>}</Load>
        {role && role.people > 0 && <p className="text-soft">This changes what {role.people} {role.people === 1 ? "person" : "people"} can do, at once.</p>}
        <Problem error={save.error ?? remove.error} />
        <div className="flex justify-between"><Button type="submit" look="main" busy={save.isPending}>Save role</Button>{role && role.people === 0 && <Button look="danger" busy={remove.isPending} onClick={() => remove.mutate()}>Delete role</Button>}</div>
      </form>
    </Dialog>
  );
}
