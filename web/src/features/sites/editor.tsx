"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import type { Site, SiteIn } from "@api";
import { ApiError, call, useGet, useSend } from "@/shared/api";
import { Button, Check, Head, Input, Load, Panel, Problem, Select } from "@/shared/ui";
import { SiteMap } from "./map";

const NEW: Partial<SiteIn> = { code: "", name: "", address: "", radius_m: 150, outside_policy: "block", face_policy: "block", gps_tolerance_m: 30, max_accuracy_m: 100, active: true };

export function SiteEditor({ id }: { id: string | null }) {
  const q = useGet<Site[]>(id ? "/sites" : null);
  if (!id) return <Form first={NEW} id={null} />;
  return <Load q={q}>{(all) => { const s = all.find((x) => x.id === id); return s ? <Form key={id} first={s} id={id} /> : <Problem error={new ApiError(404, "not_found", "This site was not found.")} />; }}</Load>;
}

function Form({ first, id }: { first: Partial<SiteIn>; id: string | null }) {
  const router = useRouter();
  const [v, setV] = useState(first);
  const [place, setPlace] = useState(first.lat === undefined ? "" : `${first.lat}, ${first.lng}`);
  const [note, setNote] = useState("");
  const set = (x: Partial<SiteIn>) => setV((old) => ({ ...old, ...x }));
  const save = useSend(() => call(id ? "PUT" : "POST", id ? `/sites/${id}` : "/sites", v), () => router.push("/sites"));
  const point = v.lat !== undefined && v.lng !== undefined ? { lat: v.lat, lng: v.lng } : null;

  function move(p: { lat: number; lng: number }) {
    set(p);
    setPlace(`${p.lat}, ${p.lng}`);
    setNote("");
  }
  function typed(text: string) {
    setPlace(text);
    const m = text.match(/^\s*(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)\s*$/);
    const lat = Number(m?.[1]), lng = Number(m?.[2]);
    set(m && Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? { lat, lng } : { lat: undefined, lng: undefined });
  }
  function here() {
    if (!navigator.geolocation) return setNote("This browser can't tell the location.");
    setNote("Finding your location");
    navigator.geolocation.getCurrentPosition(
      (p) => { move({ lat: Number(p.coords.latitude.toFixed(6)), lng: Number(p.coords.longitude.toFixed(6)) }); setNote(`Accurate to about ${Math.round(p.coords.accuracy)} m. Check it on the map: a computer is often wrong.`); },
      () => setNote("The browser didn't give a location. Click on the map instead."), { enableHighAccuracy: true, timeout: 15_000 });
  }
  const radius = v.radius_m ?? 150;
  return (
    <>
      <Head title={id ? first.name ?? "Site" : "Add a site"} note="Click the map to set the middle of the site, then choose how far people may be from it." />
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(); }} className="grid gap-6 lg:grid-cols-2">
        <Panel className="flex flex-col gap-5 p-5">
          <div className="grid gap-4 sm:grid-cols-[2fr_1fr]"><Input label="Site name" required maxLength={120} value={v.name} onChange={(e) => set({ name: e.target.value })} /><Input label="Short code" required maxLength={20} pattern="[A-Za-z0-9_\-]+" value={v.code} onChange={(e) => set({ code: e.target.value })} /></div>
          <Input label="Address" maxLength={300} value={v.address} onChange={(e) => set({ address: e.target.value })} />
          <div><Input label="Latitude, longitude" required value={place} onChange={(e) => typed(e.target.value)} placeholder="26.846700, 80.946200" help="In Google Maps: right-click the place, click the numbers, paste them here." /><div className="mt-2 flex items-center gap-3"><Button small onClick={here}>I am at the site now</Button><span role="status" className="text-sm text-soft">{note}</span></div></div>
          <div>
            <Input label={`Radius: ${radius} metres`} type="range" min={20} max={1000} step={10} value={Math.min(radius, 1000)} onChange={(e) => set({ radius_m: Number(e.target.value) })} />
            <Input label="Exact radius (20 to 5000 metres)" type="number" min={20} max={5000} required value={radius || ""} onChange={(e) => set({ radius_m: Number(e.target.value) })} />
          </div>
          <Select label="Somebody punches outside the circle" value={v.outside_policy} onChange={(e) => set({ outside_policy: e.target.value as SiteIn["outside_policy"] })}><option value="block">Refuse the punch</option><option value="review">Accept it, and a supervisor checks</option></Select>
          <Select label="Selfie" value={v.face_policy} onChange={(e) => set({ face_policy: e.target.value as SiteIn["face_policy"] })} help="The selfie is compared with the face photo that was approved for the person.">
            <option value="block">The face must match, or the punch is refused</option><option value="review">Compare; a supervisor checks if it is different</option><option value="photo">Take a selfie, but don&apos;t compare it</option><option value="off">No selfie</option>
          </Select>
          {(v.face_policy === "block" || v.face_policy === "review") && <Check label={<>Ask for a second selfie with the head turned<span className="block text-sm text-soft">Stops people who hold up a printed photo. A punch takes about 3 seconds longer.</span></>} checked={v.head_turn ?? false} onChange={(e) => set({ head_turn: e.target.checked })} />}
          <details><summary className="min-h-9 cursor-pointer font-medium text-brand">GPS details</summary><div className="mt-3 grid gap-4 sm:grid-cols-2">
            <Input label="Forgive at the edge (metres)" type="number" min={0} max={100} value={v.gps_tolerance_m} onChange={(e) => set({ gps_tolerance_m: Number(e.target.value) })} help="GPS is rarely exact. 30 is a good value." />
            <Input label="Worst GPS accuracy (metres)" type="number" min={20} max={500} value={v.max_accuracy_m} onChange={(e) => set({ max_accuracy_m: Number(e.target.value) })} help="A weaker reading is not trusted." />
          </div></details>
          <Check label="This site is open" checked={v.active ?? true} onChange={(e) => set({ active: e.target.checked })} />
          <Problem error={save.error} />
          <div><Button type="submit" look="main" busy={save.isPending} disabled={!point}>{id ? "Save site" : "Add site"}</Button></div>
        </Panel>
        <SiteMap point={point} radius={radius} onMove={move} />
      </form>
    </>
  );
}
