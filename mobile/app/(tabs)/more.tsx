import { router } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { space } from "@/core/theme";
import { Button, Card, Link, Row, Screen, T } from "@/core/ui";
import { useWords } from "@/core/words";
import { LanguageSwitch } from "@/features/session/language";
import { useMe, useSession, version } from "@/features/session/session";

export default function More() {
  const me = useMe();
  const { t } = useWords();
  const { signOut, waiting } = useSession();
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const face = me.face_state === "approved" ? "face_approved" : me.face_state === "pending" ? "face_pending" : "face_none";
  return (
    <Screen>
      <View><T size="title" bold accessibilityRole="header">{me.name}</T><T soft>{[me.employee_code, me.job_title, me.department].filter(Boolean).join(", ")}</T></View>
      <Card>
        <Row style={{ justifyContent: "space-between" }}><T soft>{t("site")}</T><T bold>{me.site?.name ?? "–"}</T></Row>
        <Row style={{ justifyContent: "space-between" }}><T soft>{t("shift")}</T><T bold>{me.shift ? `${me.shift.name}, ${me.shift.start_time} – ${me.shift.end_time}` : "–"}</T></Row>
      </Card>
      <Card style={{ padding: 0, gap: 0, overflow: "hidden" }}>
        <Link icon="bell" label={t("messages")} detail={me.unread ? String(me.unread) : undefined} onPress={() => router.push("/messages")} />
        <Link icon="sun" label={t("leave")} onPress={() => router.push("/leave")} />
        <Link icon="user" label={t("face_title")} detail={t(face)} onPress={() => router.push("/face")} />
      </Card>
      <Card><Row style={{ justifyContent: "space-between" }}><T>{t("language")}</T><LanguageSwitch /></Row></Card>
      {asking ? (
        <Card style={{ gap: space.m }}><T bold>{t("sign_out_sure")}</T>{waiting > 0 && <T>{t("sign_out_waiting", { n: waiting })}</T>}<Button look="danger" label={t("sign_out")} busy={busy} onPress={() => { setBusy(true); void signOut(); }} /><Button label={t("cancel")} onPress={() => setAsking(false)} /></Card>
      ) : <Button icon="log-out" label={t("sign_out")} onPress={() => setAsking(true)} />}
      <T size="small" soft center>{t("version", { v: version })}</T>
    </Screen>
  );
}
