import { useQuery } from "@tanstack/react-query";
import { router } from "expo-router";
import { useState } from "react";
import type { LeaveBalance, LeavePreview } from "@api";
import { call } from "@/core/api";
import { Calendar, type Span } from "@/core/calendar";
import { useGet, useSend } from "@/core/query";
import { space } from "@/core/theme";
import { Banner, Button, Card, Choice, Input, Load, Problem, Row, Screen, T } from "@/core/ui";
import { useWords } from "@/core/words";

/** Kind, days, reason. The server counts the working days, so the number is always the one HR sees. */
export default function LeaveAsk() {
  const w = useWords();
  const { t } = w;
  const types = useGet<LeaveBalance[]>("/leave/balances/me");
  const [type, setType] = useState("");
  const [span, setSpan] = useState<Span>(null);
  const [half, setHalf] = useState<"" | "first" | "second">("");
  const [reason, setReason] = useState("");
  const chosen = types.data?.find((x) => x.type_id === type);
  const one = !!span && span.start === span.end && !!chosen?.half_day;
  const body = { type_id: type, start_day: span?.start, end_day: span?.end, half: one ? half : "" };
  const sum = useQuery({ queryKey: ["leave-preview", body], enabled: !!span && !!type, retry: false, queryFn: () => call<LeavePreview>("POST", "/leave/preview", body) });
  const leave = () => (router.canGoBack() ? router.back() : router.replace("/leave"));
  const send = useSend(() => call("POST", "/leave/requests", { ...body, reason }), leave);
  const ready = !!sum.data && sum.data.days > 0 && reason.trim().length >= 3;
  return (
    <Screen edges={["top", "bottom"]} footer={<><Problem error={send.error} /><Button look="main" label={t("send")} disabled={!ready} busy={send.isPending} onPress={() => send.mutate()} /><Button label={t("cancel")} onPress={leave} /></>}>
      <T size="title" bold accessibilityRole="header">{t("leave_ask")}</T>
      <T bold>{t("leave_kind")}</T>
      <Load q={types}>{(all) => <Row>{all.filter((x) => x.active).map((x) => <Choice key={x.type_id} label={x.uses_balance ? `${x.name} (${x.available})` : x.name} on={type === x.type_id} onPress={() => setType(x.type_id)} />)}</Row>}</Load>
      <T bold>{t("leave_days")}</T>
      <Calendar value={span} onChange={setSpan} />
      {one && <Row><Choice label={t("full_day")} on={half === ""} onPress={() => setHalf("")} /><Choice label={t("half_first")} on={half === "first"} onPress={() => setHalf("first")} /><Choice label={t("half_second")} on={half === "second"} onPress={() => setHalf("second")} /></Row>}
      {sum.data ? (
        <Card style={{ gap: space.xs }}>
          <T bold>{span ? w.days(span.start, span.end) : ""}</T>
          <T>{sum.data.days > 0 ? t("working_days", { n: sum.data.days }) : t("e_no_working_days")}</T>
          {sum.data.extra > 0 && <Banner tone="wait" icon="alert-triangle" title={t("extra_days", { n: sum.data.extra })}>{t("extra_help")}</Banner>}
        </Card>
      ) : sum.error ? <Problem error={sum.error} /> : <T soft>{t(type ? "calendar_help" : "leave_kind_first")}</T>}
      <Input label={t("reason")} help={t("leave_reason_help")} value={reason} onChangeText={setReason} multiline maxLength={500} />
    </Screen>
  );
}
