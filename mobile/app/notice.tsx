import { View } from "react-native";
import { call } from "@/core/api";
import { useSend } from "@/core/query";
import { color, space } from "@/core/theme";
import { Button, Card, Icon, Problem, Screen, T, type IconName } from "@/core/ui";
import { useWords, type Word } from "@/core/words";
import { LanguageSwitch } from "@/features/session/language";
import { useMe, useSession } from "@/features/session/session";

const LINES: [IconName, Word][] = [["map-pin", "privacy_1"], ["camera", "privacy_2"], ["eye", "privacy_3"], ["trash-2", "privacy_4"], ["help-circle", "privacy_5"]];

export default function Notice() {
  const { t, lang } = useWords();
  const me = useMe();
  const { refresh } = useSession();
  const accept = useSend(() => call("POST", "/me/notice", { version: me.notice_version, language: lang }), () => void refresh());
  return (
    <Screen edges={["top", "bottom"]} footer={<><Problem error={accept.error} /><Button look="main" label={t("understood")} busy={accept.isPending} onPress={() => accept.mutate()} /></>}>
      <View style={{ alignItems: "flex-end" }}><LanguageSwitch /></View>
      <T size="title" bold accessibilityRole="header">{t("privacy")}</T>
      <Card style={{ gap: space.l }}>{LINES.map(([icon, key]) => <View key={key} style={{ flexDirection: "row", gap: space.m }}><Icon name={icon} tint={color.brand} /><T style={{ flex: 1 }}>{t(key)}</T></View>)}</Card>
    </Screen>
  );
}
