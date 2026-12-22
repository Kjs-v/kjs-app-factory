"use client";
import { useState } from "react";
import type { Correction, Face, ReviewItem, Summary } from "@api";
import { call, useGet, useList, useMe, useSend } from "@/shared/api";
import { Area, Button, Dialog, Head, Load, More, Panel, Problem, Tag, useParam } from "@/shared/ui";
import { WaitingLeave } from "../leave/waiting";
import { day, label, time, when } from "@/shared/words";

export function Approvals() {
  const me = useMe().data;
  const count = useGet<Summary>("/attendance/summary").data;
  const tabs = [
    { key: "punches", text: "Punches", need: "punches.review", n: count?.waiting_punches },
    { key: "corrections", text: "Corrections", need: "corrections.decide", n: count?.waiting_corrections },
    { key: "leave", text: "Leave", need: "leave.decide", n: count?.waiting_leave },
    { key: "faces", text: "Face photos", need: "faces.review", n: count?.waiting_faces },
  ].filter((t) => me?.permissions.includes(t.need) || (t.key === "leave" && me?.permissions.includes("leave.approve_hr")));
  const [tab, setTab] = useParam("tab", tabs[0]?.key ?? "");
  return (
    <>
      <Head title="Approvals" note="Your own requests never appear here. Another person has to decide on them." />
      <div className="mb-4 flex flex-wrap gap-2">
        {tabs.map((t) => <Button key={t.key} look={tab === t.key ? "main" : "plain"} aria-pressed={tab === t.key} onClick={() => setTab(t.key)}>{t.text}{t.n ? <b className="tabular-nums">{t.n}</b> : null}</Button>)}
      </div>
      {tab === "punches" && <Punches />}
      {tab === "corrections" && <Corrections />}
      {tab === "leave" && <WaitingLeave />}
      {tab === "faces" && <Faces />}
    </>
  );
}

/** Yes is one click. No always asks for the reason, because the employee will read it. */
function Decide({ path, who }: { path: string; who: string }) {
  const [asking, setAsking] = useState(false);
  const [note, setNote] = useState("");
  const send = useSend((approve: boolean) => call("POST", path, { approve, note: approve ? "" : note }), () => setAsking(false));
  return (
    <div className="flex flex-col gap-2">
      <div className="flex gap-2">
        <Button look="main" busy={send.isPending && !asking} onClick={() => send.mutate(true)}>Approve</Button>
        <Button look="danger" onClick={() => setAsking(true)}>Reject</Button>
      </div>
      {!asking && <Problem error={send.error} />}
      {asking && (
        <Dialog title={`Reject for ${who}?`} onClose={() => setAsking(false)}>
          <Area label="Reason" help={`${who} will see this.`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={300} autoFocus />
          <Problem error={send.error} />
          <Button look="danger" busy={send.isPending} disabled={note.trim().length < 3} onClick={() => send.mutate(false)}>Reject</Button>
        </Dialog>
      )}
    </div>
  );
}

function Photo({ src, who }: { src: string; who: string }) {
  const [show, setShow] = useState(false);
  const [broken, setBroken] = useState(false);
  if (broken) return <div className="grid size-36 place-items-center rounded-lg bg-ground text-sm text-soft">No photo</div>;
  if (!show) return <button type="button" onClick={() => setShow(true)} className="size-36 rounded-lg border border-line bg-ground text-sm text-soft hover:border-soft">Show photo</button>;
  // eslint-disable-next-line @next/next/no-img-element -- private photo, must not go through the image cache
  return <img src={`/api/v1${src}`} alt={`Photo of ${who}`} onError={() => setBroken(true)} className="size-36 rounded-lg object-cover" />;
}

function Punches() {
  const list = useList<ReviewItem>("/punches/waiting", {}, 60_000);
  return (
    <Panel>
      <Load q={{ ...list, data: list.items }} empty="Nothing to check. Marked punches appear here.">{(items) => items.map((r) => (
        <article key={r.punch.id} className="flex flex-wrap gap-5 border-b border-line p-5 last:border-0">
          {r.has_photo && <Photo src={`/punches/${r.punch.id}/photo`} who={r.name} />}
          <div className="min-w-60 flex-1">
            <h2 className="text-lg font-semibold">{r.name} <span className="font-normal text-soft">{r.employee_code}</span></h2>
            <p>Punched {r.punch.kind} at <b>{when(r.punch.at)}</b>{r.site_name && `, ${r.site_name}`}</p>
            {r.punch.flags.includes("offline") && <p className="text-soft">The server got it at {when(r.received_at)}.</p>}
            <div className="my-2 flex flex-wrap gap-1.5">{r.punch.flags.map((f) => <Tag key={f} tone="wait">{label(f)}</Tag>)}</div>
            <p className="text-sm text-soft">
              {r.punch.distance_m !== null && `${r.punch.distance_m} m from the middle of the site (limit ${r.radius_m} m). `}
              {r.face_score !== null && `Face likeness ${Math.max(0, Math.round(r.face_score * 100))} of 100. `}
              {r.lat !== null && <a className="text-brand underline" target="_blank" rel="noreferrer" href={`https://www.openstreetmap.org/?mlat=${r.lat}&mlon=${r.lng}#map=17/${r.lat}/${r.lng}`}>See the place on a map</a>}
            </p>
          </div>
          <Decide path={`/punches/${r.punch.id}/decision`} who={r.name} />
        </article>
      ))}</Load>
      <More q={list} />
    </Panel>
  );
}

function Corrections() {
  const list = useList<Correction>("/corrections/waiting", {}, 60_000);
  return (
    <Panel>
      <Load q={{ ...list, data: list.items }} empty="No corrections are waiting.">{(items) => items.map((c) => (
        <article key={c.id} className="flex flex-wrap items-start gap-5 border-b border-line p-5 last:border-0">
          <div className="min-w-60 flex-1">
            <h2 className="text-lg font-semibold">{c.name} <span className="font-normal text-soft">{c.employee_code}</span></h2>
            <p>{day(c.day)}: asks for <b>{time(c.asked_in)} to {time(c.asked_out)}</b></p>
            <p className="text-soft">On record: {time(c.first_in)} to {time(c.last_out)}</p>
            <p className="mt-2 border-l-2 border-line pl-3">{c.reason}</p>
          </div>
          <Decide path={`/corrections/${c.id}/decision`} who={c.name} />
        </article>
      ))}</Load>
      <More q={list} />
    </Panel>
  );
}

function Faces() {
  const list = useList<Face>("/faces/waiting", {}, 60_000);
  return (
    <Panel>
      <p className="border-b border-line p-5 text-soft">Approve only if this is really the person. Every later selfie is compared with this photo.</p>
      <Load q={{ ...list, data: list.items }} empty="No face photos are waiting.">{(items) => items.map((f) => (
        <article key={f.id} className="flex flex-wrap items-start gap-5 border-b border-line p-5 last:border-0">
          <Photo src={`/faces/${f.id}/photo`} who={f.name} />
          <div className="min-w-60 flex-1"><h2 className="text-lg font-semibold">{f.name}</h2><p className="text-soft">{f.employee_code}, sent {when(f.created_at)}</p></div>
          <Decide path={`/faces/${f.id}/decision`} who={f.name} />
        </article>
      ))}</Load>
      <More q={list} />
    </Panel>
  );
}
