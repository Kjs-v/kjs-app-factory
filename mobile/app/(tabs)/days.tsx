import { router } from "expo-router";
import { useState } from "react";
import { Pressable, View } from "react-native";
import type { Month } from "@api";
import { useGet } from "@/core/query";
import { color, space } from "@/core/theme";
import { Button, Card, Load, Row, Screen, Status, T } from "@/core/ui";
import { indiaDay, moveMonth, useWords } from "@/core/words";

export default function Days() {
  const now = indiaDay().slice(0, 7);
  const [month, setMonth] = useState(now);
  const w = useWords();
  const q = useGet<Month>(`/attendance/me?month=${month}`);
  return (
    <Screen onRefresh={() => void q.refetch()} refreshing={q.isRefetching}>
      <T size="title" bold accessibilityRole="header">{w.month(month)}</T>
      <Row style={{ flexWrap: "nowrap" }}><Button icon="chevron-left" label={w.t("earlier")} onPress={() => setMonth(moveMonth(month, -1))} style={{ flex: 1 }} /><Button label={w.t("later")} disabled={month >= now} onPress={() => setMonth(moveMonth(month, 1))} style={{ flex: 1 }} /></Row>
      <Button icon="sun" label={w.t("leave")} onPress={() => router.push("/leave")} />
      <Load q={q}>{(m) => m.days.length === 0 ? <T soft center style={{ padding: space.xl }}>{w.t("nothing_month")}</T> : (
        <>
          {m.totals.worked_minutes ? <Card><Row>{["present", "half_day", "absent", "on_leave", "half_leave", "punch_missing"].filter((k) => m.totals[k]).map((k) => <Row key={k} style={{ marginRight: space.s }}><T bold>{m.totals[k]}</T><Status value={k} /></Row>)}</Row><T soft>{w.t("worked", { hours: w.hours(m.totals.worked_minutes ?? 0) })}</T></Card> : null}
          <Card style={{ padding: 0, gap: 0, overflow: "hidden" }}>{m.days.map((d, i) => (
            <Pressable key={d.day} accessibilityRole="button" onPress={() => router.push({ pathname: "/day/[date]", params: { date: d.day } })} style={({ pressed }) => ({ padding: space.m, gap: space.xs, borderTopWidth: i ? 1 : 0, borderColor: color.line, backgroundColor: pressed ? color.ground : undefined })}>
              <Row style={{ justifyContent: "space-between" }}><T bold>{w.day(d.day)}</T><Status value={d.status} /></Row>
              {(d.first_in || d.last_out) && <T soft>{w.time(d.first_in)} – {w.time(d.last_out)}{d.worked_minutes ? `, ${w.hours(d.worked_minutes)}` : ""}</T>}
              {d.correction === "pending" && <View><Status value="pending" /></View>}
            </Pressable>
          ))}</Card>
        </>
      )}</Load>
    </Screen>
  );
}
