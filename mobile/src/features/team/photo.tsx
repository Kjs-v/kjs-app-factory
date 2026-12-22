import { useState } from "react";
import { Image } from "react-native";
import { callBytes } from "@/core/api";
import { Button, T } from "@/core/ui";
import { useWords } from "@/core/words";

/** Private photo: loaded only when asked, kept in memory only, and every view is in the audit log. */
export function PrivatePhoto({ path, who }: { path: string; who: string }) {
  const { t } = useWords();
  const [state, setState] = useState<"off" | "busy" | "none" | { uri: string }>("off");
  if (typeof state === "object") return <Image source={{ uri: state.uri }} accessibilityLabel={who} style={{ width: 200, height: 240, borderRadius: 12 }} resizeMode="cover" />;
  if (state === "none") return <T soft>{t("no_photo")}</T>;
  return <Button icon="image" label={t("show_photo")} busy={state === "busy"} onPress={() => { setState("busy"); callBytes(path).then((uri) => setState({ uri }), () => setState("none")); }} />;
}
