import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import type { DayDetail } from "@api";
import { call } from "@/core/api";
import { useGet, useSend } from "@/core/query";
import { Banner, Button, Card, Check, Input, Load, Problem, Row, Screen, Status, T } from "@/core/ui";
import { india, inMoment, moment, useWords } from "@/core/words";
import { PunchLines } from "@/features/punch/lines";
import { useMe } from "@/features/session/session";

export default function Day() {
  const { date } = useLocalSearchParams<{ date: string }>();
  const w = useWords();
  const me = useMe();
  const q = useGet<DayDetail>(`/attendance/me/${date}`);
  const [open, setOpen] = useState(false);
  const [sent, setSent] = useState(false);
  return (
    <Screen edges={["top", "bottom"]} onRefresh={() => void q.refetch()} refreshing={q.isRefetching} footer={!open && <><Load q={{ ...q, error: null }}>{(d) => d.can_correct && !sent ? <Button look="main" label={w.t("correct")} onPress={() => setOpen(true)} /> : null}</Load><Button label={w.t("close")} onPress={() => router.back()} /></>}>
      <T size="title" bold accessibilityRole="header">{w.day(date)}</T>
      {sent && <Banner tone="good" icon="check" title={w.t("asked")} />}
      <Load q={q}>{(d) => (
        <>
          {d.summary && <Row><Status value={d.summary.status} />{d.summary.worked_minutes > 0 && <T>{w.t("worked", { hours: w.hours(d.summary.worked_minutes) })}</T>}{me.show_late && d.summary.late_minutes > 0 && <T soft>{w.t("late_by", { n: d.summary.late_minutes })}</T>}{d.summary.correction && <Status value={d.summary.correction} />}</Row>}
          <Card>{d.punches.length ? <PunchLines punches={d.punches} /> : <T soft>{w.t("no_punches")}</T>}</Card>
          {open && <Form date={date} d={d} shift={me.shift?.start_time ?? "09:00"} night={me.shift !== null && me.shift !== undefined && me.shift.end_time < me.shift.start_time} close={() => setOpen(false)} done={() => { setOpen(false); setSent(true); }} />}
        </>
      )}</Load>
    </Screen>
  );
}
const TIME = /^([01]?\d|2[0-3])[:.]([0-5]\d)$/;
const clean = (v: string) => { const m = v.trim().match(TIME); return m ? `${m[1]!.padStart(2, "0")}:${m[2]}` : null; };
function Form({ date, d, night, shift, close, done }: { date: string; d: DayDetail; night: boolean; shift: string; close: () => void; done: () => void }) {
  const { t, time } = useWords();
  const first = d.summary?.first_in, last = d.summary?.last_out;
  const [a, setA] = useState(first ? time(first) : "");
  const [b, setB] = useState(last ? time(last) : "");
  const [next, setNext] = useState(last ? india(new Date(last)).toISOString().slice(0, 10) > date : night);
  const [reason, setReason] = useState("");
  const [bad, setBad] = useState(false);
  const send = useSend((body: object) => call("POST", "/corrections", body), done);
  function submit() {
    const x = clean(a), y = b.trim() ? clean(b) : "";
    setBad(x === null || y === null);
    if (x !== null && y !== null) send.mutate({ day: date, asked_in: first && x === time(first) ? first : inMoment(date, x, shift), asked_out: y ? moment(date, y, next ? 1 : 0) : null, reason });
  }
  return (
    <Card style={{ gap: 16 }}>
      <T size="large" bold>{t("correct")}</T><T soft>{t("correct_help")}</T>
      <Input label={t("time_in")} help={t("time_help")} value={a} onChangeText={setA} keyboardType="numbers-and-punctuation" maxLength={5} placeholder="09:00" />
      <Input label={t("time_out")} value={b} onChangeText={setB} keyboardType="numbers-and-punctuation" maxLength={5} placeholder="18:00" />
      <Check label={t("next_day")} value={next} onChange={setNext} />
      <Input label={t("reason")} value={reason} onChangeText={setReason} multiline maxLength={300} />
      {bad && <Banner tone="stop" icon="alert-circle" title={t("bad_time")} />}<Problem error={send.error} />
      <Button look="main" label={t("send")} busy={send.isPending} disabled={reason.trim().length < 3 || !a.trim()} onPress={submit} /><Button label={t("cancel")} onPress={close} />
    </Card>
  );
}
