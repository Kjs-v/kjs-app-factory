import { router } from "expo-router";
import { useState } from "react";
import { ScrollView } from "react-native";
import type { Correction, Face, LeaveRequest, ReviewItem } from "@api";
import { call } from "@/core/api";
import { useList, useSend } from "@/core/query";
import { space } from "@/core/theme";
import { Button, Card, Input, Load, Problem, Row, Screen, T, Tag } from "@/core/ui";
import { useWords, type Word } from "@/core/words";
import { PrivatePhoto } from "@/features/team/photo";
import { useMe } from "@/features/session/session";

const TABS: { key: Word; need: string[] }[] = [{ key: "punches", need: ["punches.review"] }, { key: "corrections", need: ["corrections.decide"] }, { key: "leave", need: ["leave.decide", "leave.approve_hr"] }, { key: "faces", need: ["faces.review"] }];

export default function Approvals() {
  const { t } = useWords();
  const me = useMe();
  const tabs = TABS.filter((x) => x.need.some((p) => me.permissions.includes(p)));
  const [tab, setTab] = useState<Word | undefined>(tabs[0]?.key);
  return (
    <Screen edges={["top", "bottom"]} footer={<Button label={t("close")} onPress={() => router.back()} />}>
      <T size="title" bold accessibilityRole="header">{t("approvals")}</T>
      <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: space.s }}>{tabs.map((x) => <Button key={x.key} label={t(x.key)} look={tab === x.key ? "main" : "plain"} onPress={() => setTab(x.key)} />)}</ScrollView>
      {tab === "punches" && <Punches />}{tab === "corrections" && <Corrections />}{tab === "leave" && <Leaves />}{tab === "faces" && <Faces />}
    </Screen>
  );
}
function Decide({ path, short = 0, body }: { path: string; short?: number; body?: object }) {
  const { t } = useWords();
  const [open, setOpen] = useState(false);
  const [note, setNote] = useState("");
  const send = useSend((answer: boolean | "unpaid" | "advance") => call("POST", path, { ...body, approve: !!answer, note: answer ? "" : note, ...(typeof answer === "string" ? { extra_as: answer } : {}) }));
  return (
    <>
      <Problem error={send.error} />
      {open ? <><Input label={t("reason")} value={note} onChangeText={setNote} multiline maxLength={300} autoFocus /><Button look="danger" label={t("reject")} disabled={note.trim().length < 3} busy={send.isPending} onPress={() => send.mutate(false)} /><Button look="quiet" label={t("cancel")} onPress={() => setOpen(false)} /></>
        : short > 0 ? <><Button look="main" label={t("as_unpaid", { n: short })} busy={send.isPending} onPress={() => send.mutate("unpaid")} /><Button label={t("as_advance", { n: short })} disabled={send.isPending} onPress={() => send.mutate("advance")} /><Button look="danger" label={t("reject")} disabled={send.isPending} onPress={() => setOpen(true)} /></>
        : <Row style={{ flexWrap: "nowrap" }}><Button look="main" label={t("approve")} busy={send.isPending} onPress={() => send.mutate(true)} style={{ flex: 1 }} /><Button look="danger" label={t("reject")} disabled={send.isPending} onPress={() => setOpen(true)} style={{ flex: 1 }} /></Row>}
    </>
  );
}
type Q = { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown };
function More({ q }: { q: Q }) {
  const { t } = useWords();
  return q.hasNextPage ? <Button label={t("more_items")} busy={q.isFetchingNextPage} onPress={() => q.fetchNextPage()} /> : null;
}
function Punches() {
  const w = useWords();
  const q = useList<ReviewItem>("/punches/waiting");
  return <><Load q={q} empty={w.t("all_done")}>{(items) => items.map((r) => (
    <Card key={r.punch.id}>
      <T size="large" bold>{r.name}</T><T soft>{r.employee_code}{r.site_name ? `, ${r.site_name}` : ""}</T>
      <T>{w.t(r.punch.kind === "in" ? "punch_in" : "punch_out")} {w.time(r.punch.at)}, {w.day(r.punch.day)}</T>
      <Row>{r.punch.flags.map((f) => <Tag key={f} tone="wait">{w.flag(f)}</Tag>)}</Row>
      {r.punch.distance_m !== null && <T soft>{w.t("m_away", { n: r.punch.distance_m })}</T>}
      {r.has_photo && <PrivatePhoto path={`/punches/${r.punch.id}/photo`} who={r.name} />}
      <Decide path={`/punches/${r.punch.id}/decision`} />
    </Card>
  ))}</Load><More q={q} /></>;
}
function Corrections() {
  const w = useWords();
  const q = useList<Correction>("/corrections/waiting");
  return <><Load q={q} empty={w.t("all_done")}>{(items) => items.map((c) => (
    <Card key={c.id}>
      <T size="large" bold>{c.name}</T><T soft>{c.employee_code}, {w.day(c.day)}</T>
      <T>{w.t("asks_for", { in: w.time(c.asked_in), out: w.time(c.asked_out) })}</T><T soft>{w.t("on_record", { in: w.time(c.first_in), out: w.time(c.last_out) })}</T><T>{c.reason}</T>
      <Decide path={`/corrections/${c.id}/decision`} />
    </Card>
  ))}</Load><More q={q} /></>;
}
function Leaves() {
  const w = useWords();
  const q = useList<LeaveRequest>("/leave/requests/waiting");
  return <><Load q={q} empty={w.t("all_done")}>{(items) => items.map((r) => (
    <Card key={r.id}>
      <T size="large" bold>{r.name}</T><T soft>{r.employee_code}{r.site_name ? `, ${r.site_name}` : ""}</T>
      <T bold>{w.days(r.start_day, r.end_day)}</T><T>{r.type_name}, {w.t("n_days", { n: r.days })}{r.half ? `, ${w.t(r.half === "first" ? "half_first" : "half_second")}` : ""}</T>
      {r.cancel_from ? <T bold>{w.t("wants_back", { day: w.day(r.cancel_from) })}</T> : null}
      {r.available != null && <T soft>{w.t("balance_is", { n: r.available })}</T>}<T>{r.reason}</T>
      <Decide path={`/leave/requests/${r.id}/decision`} body={{ step: r.cancel_from ? "cancel" : r.state }} short={r.state === "hr" && r.available != null ? Math.max(0, r.days - Math.max(0, r.available)) : 0} />
    </Card>
  ))}</Load><More q={q} /></>;
}
function Faces() {
  const w = useWords();
  const q = useList<Face>("/faces/waiting");
  return <><T soft>{w.t("face_check_help")}</T><Load q={q} empty={w.t("all_done")}>{(items) => items.map((f) => (
    <Card key={f.id}><T size="large" bold>{f.name}</T><T soft>{f.employee_code}</T><PrivatePhoto path={`/faces/${f.id}/photo`} who={f.name} /><Decide path={`/faces/${f.id}/decision`} /></Card>
  ))}</Load><More q={q} /></>;
}
