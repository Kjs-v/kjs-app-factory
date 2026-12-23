import { Pressable, View } from "react-native";
import { color, space } from "@/core/theme";
import { T } from "@/core/ui";
import { LANGUAGES, useWords, type Language } from "@/core/words";

export function LanguageSwitch() {
  const { lang, setLang } = useWords();
  const one = (l: Language, name: string) => (
    <Pressable key={l} accessibilityRole="radio" accessibilityState={{ checked: lang === l }} accessibilityLabel={name} onPress={() => setLang(l)} style={{ minHeight: 48, minWidth: 72, paddingHorizontal: space.s, alignItems: "center", justifyContent: "center", borderRadius: 11, backgroundColor: lang === l ? color.brand : "transparent" }}>
      <T bold tint={lang === l ? color.onBrand : color.soft}>{name}</T>
    </Pressable>
  );
  return <View accessibilityRole="radiogroup" style={{ flexDirection: "row", borderRadius: 13, borderWidth: 1, borderColor: color.line, backgroundColor: color.surface, padding: 2, alignSelf: "flex-end" }}>{LANGUAGES.map((l) => one(l.key, l.name))}</View>;
}
