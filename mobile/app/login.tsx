import { useState } from "react";
import { View } from "react-native";
import { call } from "@/core/api";
import { space } from "@/core/theme";
import { Button, Input, Problem, Screen, T } from "@/core/ui";
import { useWords } from "@/core/words";
import { LanguageSwitch } from "@/features/session/language";
import { useSession } from "@/features/session/session";

export default function Login() {
  const { t } = useWords();
  const { signIn } = useSession();
  const [id, setId] = useState("");
  const [code, setCode] = useState("");
  const [step, setStep] = useState<"id" | "code">("id");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  async function run(job: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try { await job(); } catch (e) { setError(e); }
    setBusy(false);
  }
  const start = () => run(async () => { await call("POST", "/auth/start", { employee_code: id.trim() }); setStep("code"); });
  return (
    <Screen edges={["top", "bottom"]}>
      <View style={{ alignItems: "flex-end" }}><LanguageSwitch /></View>
      <View style={{ flex: 1, justifyContent: "center", gap: space.l }}>
        <T size="huge" bold accessibilityRole="header">{step === "id" ? t("sign_in") : t("enter_code")}</T>
        {step === "id" ? (
          <>
            <Input key="id" label={t("employee_id")} help={t("id_help")} value={id} onChangeText={setId} autoCapitalize="characters" autoCorrect={false} autoComplete="username" maxLength={20} returnKeyType="go" onSubmitEditing={() => id.trim() && void start()} />
            <Problem error={error} />
            <Button look="main" label={t("get_code")} busy={busy} disabled={!id.trim()} onPress={() => void start()} />
            <Button look="quiet" label={t("have_code")} disabled={!id.trim() || busy} onPress={() => { setError(null); setStep("code"); }} />
          </>
        ) : (
          <>
            <T soft>{t("code_help")}</T>
            <Input key="code" label={t("code")} value={code} onChangeText={setCode} autoCapitalize="characters" autoCorrect={false} autoComplete="one-time-code" textContentType="oneTimeCode" maxLength={20} autoFocus returnKeyType="go" onSubmitEditing={() => code.trim() && void run(() => signIn(id.trim(), code.trim()))} />
            <Problem error={error} />
            <Button look="main" label={t("sign_in")} busy={busy} disabled={!code.trim()} onPress={() => void run(() => signIn(id.trim(), code.trim()))} />
            <Button look="quiet" label={t("other_id")} disabled={busy} onPress={() => { setStep("id"); setCode(""); setError(null); }} />
          </>
        )}
      </View>
    </Screen>
  );
}
