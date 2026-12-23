import { router } from "expo-router";
import { useCallback, useEffect, useState } from "react";
import { Pressable, StyleSheet, useWindowDimensions, View } from "react-native";
import type { DayDetail } from "@api";
import { useGet } from "@/core/query";
import { store } from "@/core/store";
import { color, space } from "@/core/theme";
import { Banner, Button, Icon, Link, Card, Screen, T } from "@/core/ui";
import { indiaDay, useWords } from "@/core/words";
import { onQueueChange, refusedLater, seen } from "@/features/punch/queue";
import type { PunchRow } from "@/core/store.types";
import { state, useLast } from "@/features/punch/last";
import { useMe, useSession, version } from "@/features/session/session";

const older = (a: string, b: string) => { const [x, y] = [a, b].map((v) => v.split(".").map(Number)); for (let i = 0; i < 3; i++) if ((x![i] ?? 0) !== (y![i] ?? 0)) return (x![i] ?? 0) < (y![i] ?? 0); return false; };

export default function Home() {
  const me = useMe();
  const { t, time, day, hours, why } = useWords();
  const [refused, setRefused] = useState<PunchRow[]>([]);
  useEffect(() => {
    const read = () => void refusedLater(me.id).then(setRefused, () => {});
    read();
    return onQueueChange(read);
  }, [me.id]);
  const { offline, waiting, refresh, send } = useSession();
  const today = useGet<DayDetail>("/attendance/me/now", 60_000);
  const last = useLast(me.id);
  const now = state(today.data, last);
  const [pulling, setPulling] = useState(false);
  const [busy, setBusy] = useState(false);
  const [others, setOthers] = useState(0);
  useEffect(() => { void store.waitingOfOthers(me.id).then(setOthers, () => {}); }, [me.id]);
  const pull = useCallback(async () => { setPulling(true); await refresh(); await send(); await today.refetch(); setPulling(false); }, [refresh, send, today]);
  const { width, height } = useWindowDimensions();
  const size = Math.min(width * 0.62, height * 0.36, 270);
  const kind = now.inside ? "out" : "in";
  const other = now.inside ? "in" : "out";
  const go = (k: "in" | "out") => router.push({ pathname: "/punch", params: { kind: k } });
  const face = me.site && ["block", "review"].includes(me.site.face_policy) ? me.face_state : null;
  const small = height < 700; // the button must be visible without scrolling
  const notes = (
    <>
      {offline && <Banner tone="calm" icon="wifi-off" title={t("offline_note")} />}
      {older(version, me.min_app_version) && <Banner tone="wait" icon="download" title={t("update_app")} />}
      {face === "none" && <Banner tone="wait" icon="user" title={t("add_face")} action={<Button label={t("face_start")} onPress={() => router.push("/face")} style={{ marginTop: space.s }} />}>{t("add_face_help")}</Banner>}
      {face === "pending" && <Banner tone="calm" icon="clock" title={t("face_waiting")} />}
      {waiting > 0 && <Banner tone="wait" icon="upload-cloud" title={t("waiting_n", { n: waiting })} action={<Button label={t("send_now")} busy={busy} style={{ marginTop: space.s }} onPress={() => { setBusy(true); void send().finally(() => setBusy(false)); }} />}>{t("waiting_help")}</Banner>}
      {others > 0 && <Banner tone="calm" icon="info" title={t("others_waiting", { n: others })} />}
    </>
  );
  return (
    <Screen onRefresh={() => void pull()} refreshing={pulling}>
      {refused.map((r) => <Banner key={r.id} tone="stop" icon="alert-triangle" title={t("refused_later", { kind: t(r.kind), time: `${day(indiaDay(new Date(r.captured_at)))}, ${time(r.captured_at)}` })} action={<Button label={t("ok")} style={{ marginTop: space.s }} onPress={() => void seen(r.id, r.code)} />}>{`${why(r.code ?? "unknown")}\n${t("refused_help")}`}</Banner>)}
      <View><T size="title" bold accessibilityRole="header">{t("hello", { name: me.name.split(" ")[0] ?? me.name })}</T><T soft>{day(indiaDay())}{me.site ? `, ${me.site.name}` : ""}</T></View>
      {!small && notes}

      <View style={{ alignItems: "center", justifyContent: "center", gap: space.m, flexGrow: 1, paddingVertical: space.m }}>
        <T size="large" bold tint={now.inside ? color.good : color.soft} accessibilityLiveRegion="polite">{now.at ? t(now.inside ? "inside_since" : "out_at", { time: time(now.at) }) : t("not_in")}</T>
        {/* The ring is the site's circle, and the button is the person in it */}
        <View style={[s.ring, { width: size + 44, height: size + 44, borderRadius: size, borderColor: now.inside ? color.brand : color.line, borderStyle: now.inside ? "solid" : "dashed" }]}>
          <Pressable accessibilityRole="button" accessibilityLabel={t(kind === "in" ? "punch_in" : "punch_out")} accessibilityState={{ disabled: !me.site }} disabled={!me.site} onPress={() => go(kind)}
            style={({ pressed }) => [s.button, { width: size, height: size, borderRadius: size / 2, backgroundColor: !me.site ? color.soft : kind === "in" ? (pressed ? color.brandDeep : color.brand) : pressed ? "#000" : color.ink }]}>
            <Icon name={kind === "in" ? "log-in" : "log-out"} size={38} tint={color.onBrand} />
            <T size="title" bold tint={color.onBrand} center>{t(kind === "in" ? "punch_in" : "punch_out")}</T>
          </Pressable>
        </View>
        {me.site ? <Button look="quiet" label={t(other === "in" ? "instead_in" : "instead_out")} onPress={() => go(other)} /> : <T center tint={color.stop}>{t("no_site")}</T>}
        {today.data?.summary?.worked_minutes ? <T soft>{t("today_total", { hours: hours(today.data.summary.worked_minutes) })}</T> : null}
      </View>
      {small && notes}
      {today.data && today.data.punches.length > 0 && <Card style={{ padding: 0, overflow: "hidden" }}><Link icon="list" label={today.data.punches.map((p) => `${t(p.kind === "in" ? "in" : "out")} ${time(p.at)}`).join(", ")} onPress={() => router.push({ pathname: "/day/[date]", params: { date: today.data.day } })} /></Card>}
    </Screen>
  );
}
const s = StyleSheet.create({
  ring: { borderWidth: 3, alignItems: "center", justifyContent: "center" },
  button: { alignItems: "center", justifyContent: "center", gap: space.s, padding: space.m },
});
