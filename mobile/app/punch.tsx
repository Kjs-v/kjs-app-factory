import * as Haptics from "expo-haptics";
import { router, useLocalSearchParams } from "expo-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, BackHandler, Linking, View } from "react-native";
import { call, reachable } from "@/core/api";
import { check, type Place } from "@/core/geo";
import { client } from "@/core/query";
import { color, space } from "@/core/theme";
import { Button, Icon, Screen, T, type IconName } from "@/core/ui";
import { useWords } from "@/core/words";
import { setLast } from "@/features/punch/last";
import { readPlace, type Reading } from "@/features/punch/location";
import { savePunch, sendNow } from "@/features/punch/queue";
import { Selfie } from "@/features/punch/selfie";
import { useMe, useSession } from "@/features/session/session";
import { randomUUID } from "expo-crypto";

type Step =
  | { at: "place" } | { at: "selfie"; place: Place | null; offline: boolean } | { at: "sending" }
  | { at: "done"; time: Date; review: boolean } | { at: "saved"; time: Date }
  | { at: "refused"; code: string; distance: number | null; settings?: boolean } | { at: "failed" };

/** Place, then selfie, then send. A problem with the place is told before the person poses for a photo. */
export default function PunchScreen() {
  const params = useLocalSearchParams<{ kind: string }>();
  const kind = params.kind === "out" ? "out" : "in";
  const me = useMe();
  const { refresh } = useSession();
  const site = me.site;
  const { t, why, time, metres } = useWords();
  const [step, setStep] = useState<Step>({ at: "place" });
  const alive = useRef(true);
  const working = useRef(false);
  const leave = useCallback(() => (router.canGoBack() ? router.back() : router.replace("/")), []);

  const finish = useCallback(async (place: Place | null, photo: string | null, turned: string | null, offline: boolean) => {
    if (working.current || !alive.current) return; // a double tap makes one punch, and Cancel means no punch
    working.current = true;
    setStep({ at: "sending" });
    const at = new Date();
    let id: string;
    try {
      id = await savePunch({ employeeId: me.id, kind, at, place, photo, turned, offline });
    } catch {
      working.current = false;
      return setStep({ at: "failed" });
    }
    const r = await sendNow(id, me.id).catch(() => ({ state: "waiting" as const }));
    working.current = false;
    if (r.state !== "refused") await setLast({ employee: me.id, kind, at: r.state === "sent" ? (r.answer.punch?.at ?? at.toISOString()) : at.toISOString() }).catch(() => {});
    void client.invalidateQueries();
    // HR may have changed the rules of the site: "Try again" must use the new ones
    if (r.state === "refused") await Promise.race([refresh().catch(() => {}), new Promise((done) => setTimeout(done, 3000))]);
    if (!alive.current) return;
    void Haptics.notificationAsync(r.state === "refused" ? Haptics.NotificationFeedbackType.Error : Haptics.NotificationFeedbackType.Success).catch(() => {});
    if (r.state === "sent") setStep({ at: "done", time: new Date(r.answer.punch?.at ?? at), review: r.answer.punch?.state === "waiting" });
    else if (r.state === "refused") setStep({ at: "refused", code: r.code, distance: r.distance });
    else setStep({ at: "saved", time: at });
  }, [kind, me.id, refresh]);

  const locate = useCallback(async () => {
    if (!site) return setStep({ at: "refused", code: "no_site", distance: null });
    setStep({ at: "place" });
    const reading: Reading = await readPlace().catch(() => ({ place: null, why: "not_found" as const }));
    if (!alive.current) return;
    const found = check(site, reading.place);
    // Without network the place can't be tried again later, so the punch is kept and the supervisor decides
    const noFace = me.face_state === "none" && site.face_policy === "block";
    const blocked = found.problem !== null && site.outside_policy === "block";
    const offline = (blocked || noFace) && !(await reachable());
    if (!alive.current) return;
    if (blocked && !offline) {
      const code = found.problem === "no_location" && reading.why === "not_found" ? "weak_gps" : (found.problem ?? "outside_site");
      // Only told, so that HR can see it. Nothing depends on the answer
      if (code === "outside_site" || code === "fake_location") void call("POST", "/punches/refused", { client_event_id: randomUUID(), kind, code, distance_m: found.distance === null ? null : Math.round(found.distance) }).catch(() => {});
      return setStep({ at: "refused", code, distance: found.distance, settings: reading.why === "refused" });
    }
    if (site.face_policy === "off") return void finish(reading.place, null, null, offline);
    if (noFace && !offline) return setStep({ at: "refused", code: "face_not_enrolled", distance: null });
    setStep({ at: "selfie", place: reading.place, offline });
  }, [site, me.face_state, finish, kind]);

  useEffect(() => {
    alive.current = true;
    // On the next tick, so a screen that opens and closes at once starts nothing
    const start = setTimeout(() => void locate(), 0);
    return () => { alive.current = false; clearTimeout(start); };
    // Once when the screen opens; "Try again" calls it later
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    const back = BackHandler.addEventListener("hardwareBackPress", () => step.at === "sending");
    return () => back.remove();
  }, [step.at]);

  const result = (icon: IconName, tint: string, title: string, lines: (string | null)[]) => (
    <View style={{ alignItems: "center", gap: space.m }} accessibilityLiveRegion="assertive">
      <View style={{ width: 96, height: 96, borderRadius: 48, backgroundColor: tint, alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={46} tint="#fff" /></View>
      <T size="title" bold center accessibilityRole="header">{title}</T>
      {lines.map((l) => (l ? <T key={l} center soft>{l}</T> : null))}
    </View>
  );
  const busy = (title: string, help?: string) => <View style={{ alignItems: "center", gap: space.m }} accessibilityLiveRegion="polite"><ActivityIndicator size="large" color={color.brand} /><T size="large" bold center>{title}</T>{help ? <T soft center>{help}</T> : null}</View>;
  return (
    <Screen edges={["top", "bottom"]} footer={
      step.at === "refused" ? (
        <>
          {step.settings && <Button look="main" label={t("open_settings")} onPress={() => void Linking.openSettings()} />}
          {step.code === "face_not_enrolled" ? <Button look="main" label={t("add_face")} onPress={() => router.replace("/face")} /> : step.code !== "no_site" ? <Button look={step.settings ? "plain" : "main"} icon="refresh-cw" label={t("retry")} onPress={() => void locate()} /> : null}
          <Button label={t("close")} onPress={leave} />
        </>
      ) : step.at === "failed" ? <><Button look="main" label={t("retry")} onPress={() => void locate()} /><Button label={t("close")} onPress={leave} /></>
        : step.at === "done" || step.at === "saved" ? <Button look="main" label={t("ok")} onPress={leave} />
          : step.at === "sending" ? null : <Button label={t("cancel")} onPress={leave} />
    }>
      <View style={{ flex: 1, justifyContent: "center" }}>
        {step.at === "place" && busy(t("finding", { site: site?.name ?? "" }), t("finding_help"))}
        {step.at === "selfie" && <Selfie turn={site?.head_turn && ["block", "review"].includes(site.face_policy)} onPhoto={(uri, turned) => void finish(step.place, uri, turned, step.offline)} />}
        {step.at === "sending" && busy(t("sending"))}
        {step.at === "done" && result("check", color.good, t(kind === "in" ? "done_in" : "done_out", { time: time(step.time) }), [step.review ? t("done_review") : null])}
        {step.at === "saved" && result("upload-cloud", color.wait, t("saved", { time: time(step.time) }), [t("saved_help")])}
        {step.at === "failed" && result("alert-triangle", color.stop, t("not_done", { kind: t(kind) }), [t("save_failed")])}
        {step.at === "refused" && result("x", color.stop, t("not_done", { kind: t(kind) }), [why(step.code), step.code === "outside_site" && step.distance !== null && site ? t("away", { far: metres(step.distance), limit: metres(site.radius_m) }) : null, t("no_phone_help")])}
      </View>
    </Screen>
  );
}
