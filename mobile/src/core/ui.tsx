import Feather from "@expo/vector-icons/Feather";
import type { ComponentProps, ReactNode } from "react";
import { ActivityIndicator, Pressable, RefreshControl, ScrollView, StyleSheet, Text, TextInput, View, type TextProps, type TextStyle, type ViewStyle } from "react-native";
import { SafeAreaView, type Edge } from "react-native-safe-area-context";
import { ApiError } from "./api";
import { color, radius, space, text, tones, touch, type Tone } from "./theme";
import { useWords } from "./words";

export type IconName = ComponentProps<typeof Feather>["name"];
export const Icon = ({ name, size = 22, tint = color.ink }: { name: IconName; size?: number; tint?: string }) => <Feather name={name} size={size} color={tint} accessibilityElementsHidden importantForAccessibility="no" />;

type TProps = TextProps & { size?: keyof typeof text; soft?: boolean; bold?: boolean; tint?: string; center?: boolean };
/** Text grows with the phone's own text size, up to double. */
export function T({ size = "body", soft, bold, tint, center, style, ...p }: TProps) {
  const base: TextStyle = { fontSize: text[size], lineHeight: Math.round(text[size] * 1.45), color: tint ?? (soft ? color.soft : color.ink), fontWeight: bold ? "700" : "400", textAlign: center ? "center" : undefined };
  return <Text maxFontSizeMultiplier={size === "huge" || size === "title" ? 1.4 : 2} {...p} style={[base, style]} />;
}

type BProps = { label: string; onPress: () => void; look?: "main" | "plain" | "danger" | "quiet"; icon?: IconName; busy?: boolean; disabled?: boolean; style?: ViewStyle; hint?: string };
export function Button({ label, onPress, look = "plain", icon, busy, disabled, style, hint }: BProps) {
  const fg = look === "main" ? color.onBrand : look === "danger" ? color.stop : look === "quiet" ? color.brand : color.ink;
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} accessibilityHint={hint} accessibilityState={{ disabled: !!(disabled || busy), busy }} disabled={disabled || busy} onPress={onPress}
      style={({ pressed }) => [s.button, look === "main" && { backgroundColor: pressed ? color.brandDeep : color.brand, borderColor: "transparent" }, look === "quiet" && { backgroundColor: pressed ? color.brandTint : "transparent", borderColor: "transparent" },
        (look === "plain" || look === "danger") && pressed && { backgroundColor: color.ground }, (disabled || busy) && { opacity: 0.55 }, style]}>
      {busy ? <ActivityIndicator color={fg} /> : icon ? <Icon name={icon} size={20} tint={fg} /> : null}
      <T bold tint={fg} style={{ flexShrink: 1 }} center>{label}</T>
    </Pressable>
  );
}

export const Card = ({ children, style }: { children: ReactNode; style?: ViewStyle }) => <View style={[s.card, style]}>{children}</View>;
export const Tag = ({ tone = "plain", children }: { tone?: Tone; children: string }) => <View style={[s.tag, { backgroundColor: tones[tone].bg }]}><T size="small" bold tint={tones[tone].fg}>{children}</T></View>;
const TONE: Record<string, Tone> = { working: "good", inside: "good", present: "good", half_day: "calm", absent: "stop", holiday: "calm", weekly_off: "calm", on_leave: "calm", half_leave: "calm", punch_missing: "wait", needs_review: "wait", waiting: "wait", pending: "wait", accepted: "good", approved: "good", rejected: "stop" };
export function Status({ value }: { value: string }) {
  const w = useWords();
  return <Tag tone={TONE[value] ?? "plain"}>{w.status(value)}</Tag>;
}

export function Banner({ tone, icon, title, children, action }: { tone: Tone; icon: IconName; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <View style={[s.banner, { backgroundColor: tones[tone].bg }]} accessibilityLiveRegion="polite">
      <Icon name={icon} tint={tones[tone].fg} />
      <View style={{ flex: 1, gap: space.xs }}><T bold tint={tones[tone].fg}>{title}</T>{children ? <T tint={color.ink}>{children}</T> : null}{action}</View>
    </View>
  );
}
export function Problem({ error }: { error: unknown }) {
  const w = useWords();
  return error ? <Banner tone="stop" icon="alert-circle" title={w.why(error instanceof ApiError ? error.code : "unknown")} /> : null;
}

export function Input({ label, help, ...p }: ComponentProps<typeof TextInput> & { label: string; help?: string }) {
  return (
    <View style={{ gap: space.xs }}>
      <T bold>{label}</T>
      <TextInput accessibilityLabel={label} accessibilityHint={help} placeholderTextColor={color.soft} maxFontSizeMultiplier={2} {...p} style={[s.input, p.multiline && { minHeight: 96, textAlignVertical: "top", paddingTop: 12 }]} />
      {help ? <T size="small" soft>{help}</T> : null}
    </View>
  );
}
export function Check({ label, value, onChange }: { label: string; value: boolean; onChange: (v: boolean) => void }) {
  return (
    <Pressable accessibilityRole="checkbox" accessibilityState={{ checked: value }} accessibilityLabel={label} aria-checked={value} onPress={() => onChange(!value)} style={s.check}>
      <View style={[s.box, value && { backgroundColor: color.brand, borderColor: color.brand }]}>{value ? <Icon name="check" size={18} tint={color.onBrand} /> : null}</View>
      <T style={{ flex: 1 }}>{label}</T>
    </Pressable>
  );
}

/** One of a few: the chosen one is filled. */
export const Choice = ({ label, on, onPress }: { label: string; on: boolean; onPress: () => void }) => (
  <Pressable accessibilityRole="radio" accessibilityState={{ checked: on }} aria-checked={on} accessibilityLabel={label} onPress={onPress} style={{ minHeight: 48, justifyContent: "center", paddingHorizontal: space.m, borderRadius: radius, borderWidth: 1, borderColor: on ? color.brand : color.line, backgroundColor: on ? color.brand : color.surface }}><T bold tint={on ? color.onBrand : color.ink}>{label}</T></Pressable>
);

/** Every screen: keeps clear of the notch and the buttons, scrolls on small phones, stays narrow on tablets. */
export function Screen({ children, edges = ["top"], onRefresh, refreshing = false, footer }: { children: ReactNode; edges?: Edge[]; onRefresh?: () => void; refreshing?: boolean; footer?: ReactNode }) {
  return (
    <SafeAreaView edges={edges} style={{ flex: 1, backgroundColor: color.ground }}>
      <ScrollView style={{ flex: 1 }} contentContainerStyle={s.page} keyboardShouldPersistTaps="handled" automaticallyAdjustKeyboardInsets
        refreshControl={onRefresh ? <RefreshControl refreshing={refreshing} onRefresh={onRefresh} tintColor={color.brand} colors={[color.brand]} /> : undefined}>
        {children}
      </ScrollView>
      {footer ? <View style={s.footer}>{footer}</View> : null}
    </SafeAreaView>
  );
}

/** Loading, error and empty in one place, so no screen is ever stuck or blank. */
export function Load<D>({ q, empty, children }: { q: { data?: D; error: unknown; refetch: () => unknown }; empty?: string; children: (d: D) => ReactNode }) {
  const { t } = useWords();
  if (q.data === undefined && q.error) return <View style={{ gap: space.s }}><Problem error={q.error} /><Button label={t("retry")} icon="refresh-cw" onPress={() => q.refetch()} /></View>;
  if (q.data === undefined) return <View style={s.loading} accessibilityLabel={t("loading")}><ActivityIndicator color={color.brand} /></View>;
  if (empty && Array.isArray(q.data) && q.data.length === 0) return <View style={s.loading}><T soft center>{empty}</T></View>;
  return <>{children(q.data)}</>;
}
export const Row = ({ children, style }: { children: ReactNode; style?: ViewStyle }) => <View style={[s.row, style]}>{children}</View>;
export function Link({ label, detail, icon, onPress }: { label: string; detail?: string; icon: IconName; onPress: () => void }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={detail ? `${label}, ${detail}` : label} onPress={onPress} style={({ pressed }) => [s.link, pressed && { backgroundColor: color.ground }]}>
      <Icon name={icon} tint={color.brand} /><View style={{ flex: 1 }}><T>{label}</T>{detail ? <T size="small" soft>{detail}</T> : null}</View><Icon name="chevron-right" tint={color.soft} />
    </Pressable>
  );
}

const s = StyleSheet.create({
  button: { minHeight: touch, borderRadius: radius, borderWidth: 1, borderColor: color.line, backgroundColor: color.surface, paddingHorizontal: space.m, paddingVertical: space.s, flexDirection: "row", gap: space.s, alignItems: "center", justifyContent: "center" },
  card: { backgroundColor: color.surface, borderRadius: radius, borderWidth: 1, borderColor: color.line, padding: space.m, gap: space.s },
  tag: { borderRadius: 7, paddingHorizontal: space.s, paddingVertical: 2, alignSelf: "flex-start" },
  banner: { borderRadius: radius, padding: space.m, flexDirection: "row", gap: space.m, alignItems: "flex-start" },
  input: { minHeight: touch, borderRadius: radius, borderWidth: 1, borderColor: color.line, backgroundColor: color.surface, paddingHorizontal: space.m, fontSize: text.body, color: color.ink },
  check: { flexDirection: "row", gap: space.m, alignItems: "center", minHeight: touch },
  box: { width: 28, height: 28, borderRadius: 7, borderWidth: 2, borderColor: color.soft, alignItems: "center", justifyContent: "center" },
  page: { padding: space.m, gap: space.m, flexGrow: 1, width: "100%", maxWidth: 560, alignSelf: "center", paddingBottom: space.xl },
  footer: { padding: space.m, gap: space.s, width: "100%", maxWidth: 560, alignSelf: "center" },
  loading: { padding: space.xl, alignItems: "center" },
  row: { flexDirection: "row", alignItems: "center", gap: space.s, flexWrap: "wrap" },
  link: { flexDirection: "row", alignItems: "center", gap: space.m, minHeight: touch + 6, paddingHorizontal: space.m, paddingVertical: space.s },
});
