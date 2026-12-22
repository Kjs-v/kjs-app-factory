import { router } from "expo-router";
import { useEffect, useState } from "react";
import { Pressable } from "react-native";
import type { PersonDay, Summary } from "@api";
import { useGet, useList } from "@/core/query";
import { color, space } from "@/core/theme";
import { Button, Card, Icon, Input, Link, Load, Row, Screen, Status, T } from "@/core/ui";
import { useWords } from "@/core/words";
import { useMe } from "@/features/session/session";

export default function Team() {
  const w = useWords();
  const me = useMe();
  const [typed, setTyped] = useState("");
  const [search, setSearch] = useState("");
  useEffect(() => { const x = setTimeout(() => setSearch(typed.trim()), 350); return () => clearTimeout(x); }, [typed]);
  const sum = useGet<Summary>("/attendance/summary", 60_000);
  const list = useList<PersonDay>(`/attendance/people?limit=50&search=${encodeURIComponent(search)}`);
  const s = sum.data;
  const waiting = s ? s.waiting_punches + s.waiting_corrections + s.waiting_faces + s.waiting_leave : 0;
  const assist = me.permissions.includes("attendance.assist");
  return (
    <Screen onRefresh={() => { void sum.refetch(); void list.refetch(); }} refreshing={list.isRefetching && !list.isFetchingNextPage}>
      <T size="title" bold accessibilityRole="header">{s ? w.t("team_in", { n: s.counts.inside ?? 0, total: s.total }) : w.t("tab_team")}</T>
      <Card style={{ padding: 0, overflow: "hidden" }}><Link icon="check-square" label={w.t("approvals")} detail={waiting ? w.t("to_check", { n: waiting }) : w.t("all_done")} onPress={() => router.push("/approvals")} /></Card>
      <Input label={w.t("search")} value={typed} onChangeText={setTyped} autoCorrect={false} maxLength={60} returnKeyType="search" />
      <Load q={list} empty={w.t("nobody")}>{(items) => (
        <Card style={{ padding: 0, gap: 0, overflow: "hidden" }}>{items.map((p, i) => (
          <Pressable key={p.employee_id} accessibilityRole={assist ? "button" : undefined} disabled={!assist || p.employee_id === me.id} onPress={() => router.push({ pathname: "/assist", params: { id: p.employee_id, name: p.name, inside: p.flags.includes("inside") ? "1" : "" } })}
            style={({ pressed }) => ({ padding: space.m, gap: space.xs, borderTopWidth: i ? 1 : 0, borderColor: color.line, backgroundColor: pressed ? color.ground : undefined })}>
            <Row style={{ justifyContent: "space-between" }}><T bold style={{ flexShrink: 1 }}>{p.name}</T><Status value={p.status === "working" && p.flags.includes("inside") ? "inside" : p.status} /></Row>
            <Row style={{ justifyContent: "space-between" }}><T soft>{p.employee_code}{p.first_in ? `, ${w.time(p.first_in)} – ${w.time(p.last_out)}` : ""}</T>{assist && p.employee_id !== me.id && <Icon name="chevron-right" tint={color.soft} />}</Row>
          </Pressable>
        ))}</Card>
      )}</Load>
      {list.hasNextPage && <Button label={w.t("more_items")} busy={list.isFetchingNextPage} onPress={() => void list.fetchNextPage()} />}
    </Screen>
  );
}
