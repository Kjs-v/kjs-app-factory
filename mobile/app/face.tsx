import { router } from "expo-router";
import { useState } from "react";
import { View } from "react-native";
import { call } from "@/core/api";
import { attachCache, dropCache } from "@/core/files";
import { useSend } from "@/core/query";
import { space } from "@/core/theme";
import { Banner, Button, Card, Check, Problem, Screen, T } from "@/core/ui";
import { useWords } from "@/core/words";
import { Selfie } from "@/features/punch/selfie";
import { useMe, useSession } from "@/features/session/session";

export default function Face() {
  const me = useMe();
  const { t } = useWords();
  const { refresh } = useSession();
  const [agree, setAgree] = useState(false);
  const [step, setStep] = useState<"read" | "photo" | "done" | "remove">("read");
  const send = useSend((uri: string) => call("POST", "/me/face", async () => {
    const form = new FormData();
    form.append("consent", "true");
    await attachCache(form, "photo", uri);
    return form;
  }, 45), () => { setStep("done"); void refresh(); });
  const remove = useSend(() => call("DELETE", "/me/face"), () => { void refresh(); router.back(); });
  const state = me.face_state;
  return (
    <Screen edges={["top", "bottom"]} footer={
      step === "read" ? <><Button look="main" icon="camera" label={state === "none" ? t("face_start") : t("face_new")} disabled={!agree} onPress={() => setStep("photo")} />{state !== "none" && <Button look="danger" label={t("face_remove")} onPress={() => setStep("remove")} />}<Button label={t("close")} onPress={() => router.back()} /></>
        : step === "remove" ? <><Problem error={remove.error} /><Button look="danger" label={t("face_remove")} busy={remove.isPending} onPress={() => remove.mutate()} /><Button label={t("cancel")} onPress={() => setStep("read")} /></>
          : <Button look={step === "done" ? "main" : "plain"} label={step === "done" ? t("ok") : t("cancel")} disabled={send.isPending} onPress={() => router.back()} />
    }>
      <T size="title" bold accessibilityRole="header">{t("face_title")}</T>
      {step === "read" && (
        <>
          <Banner tone={state === "approved" ? "good" : state === "pending" ? "wait" : "calm"} icon="user" title={t(state === "approved" ? "face_approved" : state === "pending" ? "face_pending" : "face_none")} />
          <Card style={{ gap: space.m }}><T>{t("face_why")}</T><T>{t("face_tips")}</T><Check label={t("face_agree")} value={agree} onChange={setAgree} /></Card>
        </>
      )}
      {step === "photo" && <View style={{ gap: space.m }}><Problem error={send.error} /><Selfie key={send.failureCount + send.submittedAt} note={send.isPending ? t("sending") : undefined} onPhoto={(uri) => send.mutate(uri, { onSettled: () => dropCache(uri) })} /></View>}
      {step === "done" && <Banner tone="good" icon="check" title={t("face_sent")} />}
      {step === "remove" && <T>{t("face_remove_help")}</T>}
    </Screen>
  );
}
