"use client";
import Link from "next/link";
import type { Hints } from "@api";
import { useGet } from "@/shared/api";
import { Button, Head, Load, Panel, useParam } from "@/shared/ui";
import { day } from "@/shared/words";

type Hint = Hints["items"][number];
const TEXT: Record<string, { title: string; why: string; count: (n: number) => string }> = {
  shared_phone: { title: "One phone, several people", why: "Punches of these people came from the same phone. They may share a phone, or one person punches for the other.", count: (n) => `${n} punches` },
  fake_location: { title: "Fake location app", why: "The phone reported a made-up place.", count: (n) => `${n} times` },
  same_spot: { title: "Exactly the same place every day", why: "Real GPS changes a little every time. The same place to the last digit can mean a location app.", count: (n) => `${n} days` },
  refused_often: { title: "Often refused", why: "The face did not match, or the head was not turned. Somebody may be trying for another person, or the face photo is old.", count: (n) => `${n} refusals` },
  outside_often: { title: "Often outside the circle", why: "Tried to punch from outside on many days. Ask why, or check the circle of the site.", count: (n) => `${n} days` },
  face_close: { title: "Face only just matches", why: "Look at some selfies. If it is the right person, ask for a new face photo.", count: (n) => `${n} punches` },
  clock_changed: { title: "Phone clock was changed", why: "The clock was moved between punching and sending.", count: (n) => `${n} times` },
  assisted_often: { title: "Often punched by the supervisor", why: "Meant for a missing or broken phone. If it goes on, the person needs another way to punch.", count: (n) => `${n} punches` },
};

export function LookCloser() {
  const [days, setDays] = useParam("days", "30");
  const q = useGet<Hints>(`/hints?days=${days}`);
  return (
    <>
      <Head title="Look closer" note="Patterns that deserve a second look. They are hints, not proof: talk to the person first.">
        {["7", "30", "60"].map((d) => <Button key={d} look={days === d ? "main" : "plain"} aria-pressed={days === d} onClick={() => setDays(d)}>{d} days</Button>)}
      </Head>
      <Load q={q}>{(h) => h.items.length === 0 ? <Panel className="p-6 text-soft">Nothing unusual since {day(h.since)}.</Panel> : (
        <div className="flex flex-col gap-5">{Object.entries(TEXT).map(([kind, t]) => {
          const items = h.items.filter((i) => i.kind === kind);
          return items.length > 0 && <Group key={kind} title={t.title} why={t.why} count={t.count} items={items} />;
        })}</div>
      )}</Load>
    </>
  );
}
function Group({ title, why, count, items }: { title: string; why: string; count: (n: number) => string; items: Hint[] }) {
  return (
    <Panel>
      <div className="border-b border-line p-4"><h2 className="font-semibold">{title}</h2><p className="max-w-3xl text-soft">{why}</p></div>
      <ul>{items.map((i, row) => (
        <li key={`${row} ${i.people.map((p) => p.id).join()} ${i.by?.id ?? ""}`} className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-b border-line px-4 py-3 last:border-0">
          <span>{i.people.map((p, n) => <span key={p.id}>{n > 0 && ", "}<Link href={`/employees/${p.id}`} className="font-medium hover:underline">{p.name}</Link> <span className="text-sm text-soft">{p.employee_code}</span></span>)}{i.by && <span className="text-soft">, by {i.by.name}</span>}</span>
          <span className="text-soft"><b className="text-ink tabular-nums">{count(i.count)}</b>, last on {day(i.last)}</span>
        </li>
      ))}</ul>
    </Panel>
  );
}
