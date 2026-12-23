// The same sum as the server (backend/app/core/geo.py). Here it only gives a fast answer; the server decides.
export type Circle = { lat: number; lng: number; radius_m: number; gps_tolerance_m: number; max_accuracy_m: number };
export type Place = { lat: number; lng: number; accuracy_m: number | null; fake: boolean };

export function distance(lat1: number, lng1: number, lat2: number, lng2: number): number {
  const r = (d: number) => (d * Math.PI) / 180;
  const a = Math.sin(r(lat2 - lat1) / 2) ** 2 + Math.cos(r(lat1)) * Math.cos(r(lat2)) * Math.sin(r(lng2 - lng1) / 2) ** 2;
  return 2 * 6_371_000 * Math.asin(Math.min(1, Math.sqrt(a)));
}
export function check(c: Circle, p: Place | null): { problem: string | null; distance: number | null } {
  if (!p) return { problem: "no_location", distance: null };
  const far = distance(c.lat, c.lng, p.lat, p.lng);
  const accuracy = p.accuracy_m ?? Infinity;
  const d = Math.round(far);
  if (p.fake) return { problem: "fake_location", distance: d };
  if (far > c.radius_m + Math.min(accuracy, c.gps_tolerance_m)) {
    const sure = far > c.radius_m + (accuracy === Infinity ? 0 : accuracy);
    return { problem: sure || accuracy <= c.max_accuracy_m ? "outside_site" : "weak_gps", distance: d };
  }
  return { problem: accuracy > c.max_accuracy_m ? "weak_gps" : null, distance: d };
}
