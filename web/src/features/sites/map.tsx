"use client";
import type { Circle, CircleMarker, Map as LeafletMap } from "leaflet";
import { useEffect, useRef } from "react";

type Point = { lat: number; lng: number };

/** Click the map to move the middle. The circle is exactly the area where people can punch. */
export function SiteMap({ point, radius, onMove }: { point: Point | null; radius: number; onMove: (p: Point) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<{ map: LeafletMap; ring: Circle; dot: CircleMarker } | null>(null);
  const latest = useRef({ point, radius, onMove });
  useEffect(() => {
    latest.current = { point, radius, onMove };
    const m = map.current;
    if (!m || !point) return;
    m.ring.setLatLng(point).setRadius(radius).addTo(m.map);
    m.dot.setLatLng(point).addTo(m.map);
    if (!m.map.getBounds().contains(m.ring.getBounds())) m.map.fitBounds(m.ring.getBounds(), { padding: [30, 30], animate: false });
  }, [point, radius, onMove]);
  useEffect(() => {
    let gone = false;
    void import("leaflet").then((L) => {
      if (gone || !box.current || map.current) return;
      const { point: p, radius: r } = latest.current;
      const m = L.map(box.current, { zoomAnimation: false }).setView(p ?? [22.8, 79.5], p ? 16 : 5);
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "&copy; OpenStreetMap contributors" }).addTo(m);
      const at = p ?? { lat: 0, lng: 0 };
      const ring = L.circle(at, { radius: r, color: "#0b6b57", weight: 2, fillOpacity: 0.15, interactive: false });
      const dot = L.circleMarker(at, { radius: 6, color: "#fff", weight: 2, fillColor: "#0b6b57", fillOpacity: 1, interactive: false });
      if (p) {
        ring.addTo(m);
        dot.addTo(m);
        m.fitBounds(ring.getBounds(), { padding: [30, 30] });
      }
      m.on("click", (e) => latest.current.onMove({ lat: Number(e.latlng.lat.toFixed(6)), lng: Number(e.latlng.wrap().lng.toFixed(6)) }));
      map.current = { map: m, ring, dot };
    });
    return () => {
      gone = true;
      map.current?.map.remove();
      map.current = null;
    };
  }, []);
  return <div ref={box} role="application" aria-label="Map of the site. The latitude and longitude fields do the same." className="z-0 h-80 w-full rounded-lg border border-line lg:h-full lg:min-h-112" />;
}
