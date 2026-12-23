// Browser preview only. The library's own browser version loses the second watch, so this asks the browser directly.
import type { Reading } from "./location";

export const readPlace = () =>
  new Promise<Reading>((done) => {
    navigator.geolocation.getCurrentPosition(
      ({ coords: c }) => done({ why: "ok", place: { lat: c.latitude, lng: c.longitude, accuracy_m: c.accuracy, fake: false } }),
      (e) => done({ place: null, why: e.code === e.PERMISSION_DENIED ? "refused" : "not_found" }),
      { enableHighAccuracy: true, timeout: 9000, maximumAge: 0 },
    );
  });
