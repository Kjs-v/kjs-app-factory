import * as Location from "expo-location";
import { Platform } from "react-native";
import type { Place } from "@/core/geo";

export type Reading = { place: Place | null; why: "ok" | "refused" | "off" | "not_found" };
const WAIT = 9000;
const GOOD = 25;

/** Reads the place once, for this punch. Waits a few seconds for a better reading and then takes the best one. */
export async function readPlace(): Promise<Reading> {
  let allowed = await Location.getForegroundPermissionsAsync();
  if (!allowed.granted && allowed.canAskAgain) allowed = await Location.requestForegroundPermissionsAsync();
  if (!allowed.granted) return { place: null, why: "refused" };
  if (!(await Location.hasServicesEnabledAsync())) {
    // Android can offer to turn it on without leaving the app
    if (Platform.OS === "android") await Location.enableNetworkProviderAsync().catch(() => {});
    if (!(await Location.hasServicesEnabledAsync())) return { place: null, why: "off" };
  }
  let best: Location.LocationObject | null = null;
  await new Promise<void>((done) => {
    let watch: Location.LocationSubscription | null = null;
    let over = false;
    const finish = () => {
      if (over) return;
      over = true;
      clearTimeout(timer);
      watch?.remove();
      done();
    };
    const timer = setTimeout(finish, WAIT);
    Location.watchPositionAsync({ accuracy: Location.Accuracy.Highest, timeInterval: 500, distanceInterval: 0 }, (p) => {
      if (Date.now() - p.timestamp > 60_000 && Platform.OS !== "web") return; // an old place from the phone's memory
      if (!best || (p.coords.accuracy ?? 1e9) < (best.coords.accuracy ?? 1e9)) best = p;
      if (p.mocked || (p.coords.accuracy ?? 1e9) <= GOOD) finish();
    }).then((w) => { watch = w; if (over) w.remove(); }, finish);
  });
  const found = best as Location.LocationObject | null;
  if (!found) return { place: null, why: "not_found" };
  return { why: "ok", place: { lat: found.coords.latitude, lng: found.coords.longitude, accuracy_m: found.coords.accuracy, fake: found.mocked ?? false } };
}
