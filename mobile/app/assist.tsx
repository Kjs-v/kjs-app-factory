import { randomUUID } from "expo-crypto";
import { router, useLocalSearchParams } from "expo-router";
import { useState } from "react";
import { call } from "@/core/api";
import { useSend } from "@/core/query";
import { Button, Input, Problem, Screen, T } from "@/core/ui";
import { useWords } from "@/core/words";

export default function Assist() {
  const p = useLocalSearchParams<{ id: string; name: string; inside: string }>();
  const { t } = useWords();
  const [reason, setReason] = useState("");
  const [event] = useState(randomUUID); // pressing twice still makes one punch
  const send = useSend((kind: string) => call("POST", "/punches/assisted", { client_event_id: event, employee_id: p.id, kind, reason }), () => router.back());
  const main = p.inside ? "out" : "in";
  const other = p.inside ? "in" : "out";
  const off = reason.trim().length < 3;
  return (
    <Screen edges={["top", "bottom"]} footer={<><Problem error={send.error} />
      <Button look="main" label={t(main === "in" ? "punch_in" : "punch_out")} disabled={off} busy={send.isPending} onPress={() => send.mutate(main)} />
      <Button label={t(other === "in" ? "instead_in" : "instead_out")} disabled={off || send.isPending} onPress={() => send.mutate(other)} />
      <Button look="quiet" label={t("cancel")} onPress={() => router.back()} /></>}>
      <T size="title" bold accessibilityRole="header">{t("punch_for", { name: p.name })}</T>
      <T soft>{t("punch_for_help")}</T>
      <Input label={t("reason")} value={reason} onChangeText={setReason} multiline maxLength={300} />
    </Screen>
  );
}
