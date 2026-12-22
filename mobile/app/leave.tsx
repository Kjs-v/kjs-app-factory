import { router } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import type { LeaveBalance, LeaveRequest } from "@api";
import { call } from "@/core/api";
import { useGet, useList, useSend } from "@/core/query";
import { space } from "@/core/theme";
import { Button, Card, Load, Problem, Row, Screen, T, Tag } from "@/core/ui";
import { indiaDay, useWords, type Word } from "@/core/words";

const STATE: Record<string, { word: Word; tone: "wait" | "good" | "stop" | "plain" }> = {
  manager: { word: "l_manager", tone: "wait" }, hr: { word: "l_hr", tone: "wait" }, approved: { word: "face_approved", tone: "good" }, rejected: { word: "s_rejected", tone: "stop" }, cancelled: { word: "l_cancelled", tone: "plain" },
};

export default function Leave() {
  const { t } = useWords();
  const sums = useGet<LeaveBalance[]>("/leave/balances/me");
  const list = useList<LeaveRequest>("/leave/requests/mine");
  return (
    <Screen edges={["top", "bottom"]} onRefresh={() => { void sums.refetch(); void list.refetch(); }} refreshing={sums.isRefetching || list.isRefetching}
      footer={<><Button look="main" icon="plus" label={t("leave_ask")} onPress={() => router.push("/leave-ask")} /><Button label={t("close")} onPress={() => (router.canGoBack() ? router.back() : router.replace("/"))} /></>}>
      <T size="title" bold accessibilityRole="header">{t("leave")}</T>
      <Load q={sums}>{(b) => <Card>{b.filter((x) => x.uses_balance).map((x) => (
        <Row key={x.type_id} style={{ justifyContent: "space-between" }}><T>{x.name}</T><View style={{ alignItems: "flex-end" }}><T bold>{t("days_left", { n: x.balance })}</T>{x.waiting ? <T size="small" soft>{t("days_asked", { n: x.waiting })}</T> : null}</View></Row>
      ))}<T size="small" soft>{t("leave_help")}</T></Card>}</Load>
      <Load q={list} empty={t("no_leave")}>{(items) => items.map((r) => <Item key={r.id} r={r} />)}</Load>
      {list.hasNextPage && <Button label={t("more_items")} busy={list.isFetchingNextPage} onPress={() => void list.fetchNextPage()} />}
    </Screen>
  );
}

function Item({ r }: { r: LeaveRequest }) {
  const w = useWords();
  const [asking, setAsking] = useState(false);
  const state = STATE[r.state] ?? STATE.cancelled!;
  // Days that are over stay; a running leave can end today
  const today = indiaDay();
  const from = r.state === "approved" && r.start_day < today ? today : r.start_day;
  const cancel = useSend(() => call("POST", `/leave/requests/${r.id}/cancel`, { from_day: r.state === "approved" ? from : null }), () => setAsking(false));
  const possible = r.state === "manager" || r.state === "hr" || (r.state === "approved" && !r.cancel_from && r.end_day >= today);
  const no = r.steps.filter((s) => s.decision === "rejected").at(-1);
  return (
    <Card>
      <T bold>{w.days(r.start_day, r.end_day)}</T>
      <T soft>{r.type_name}, {w.t("n_days", { n: r.days })}{r.half ? `, ${w.t(r.half === "first" ? "half_first" : "half_second")}` : ""}</T>
      <Row><Tag tone={state.tone}>{w.t(state.word)}</Tag>{r.cancel_from ? <Tag tone="wait">{w.t("l_cancel_asked")}</Tag> : null}{r.state === "approved" && r.paid && r.paid_days != null && r.paid_days < r.days ? <Tag tone="wait">{w.t("n_unpaid", { n: r.days - r.paid_days })}</Tag> : null}</Row>
      {no?.note ? <T>{w.t("decision_note", { note: no.note })}</T> : null}
      <Problem error={cancel.error} />
      {possible && (asking ? <View style={{ gap: space.s }}><T>{r.state === "approved" ? w.t("take_back_help", { day: w.day(from) }) : w.t("take_back_sure")}</T><Button look="danger" label={w.t("take_back")} busy={cancel.isPending} onPress={() => cancel.mutate()} /><Button look="quiet" label={w.t("cancel")} onPress={() => setAsking(false)} /></View>
        : <Button look="quiet" label={w.t("take_back")} onPress={() => setAsking(true)} />)}
    </Card>
  );
}
