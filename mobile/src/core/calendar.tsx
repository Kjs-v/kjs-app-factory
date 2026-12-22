import { useState } from "react";
import { Pressable, View } from "react-native";
import { color, space } from "./theme";
import { Button, Card, Row, T } from "./ui";
import { indiaDay, moveMonth, useWords } from "./words";

export type Span = { start: string; end: string } | null;

/** First tap: the first day. Second tap: the last day. A third tap starts again. */
export function pick(value: Span, day: string): Span {
  if (!value || value.start !== value.end || day < value.start) return { start: day, end: day };
  return { start: value.start, end: day };
}
/** Weeks of a month, Monday first, with empty places. */
export function weeks(month: string): (string | null)[][] {
  const [y = 2026, m = 1] = month.split("-").map(Number);
  const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;
  const total = new Date(Date.UTC(y, m, 0)).getUTCDate();
  const cells: (string | null)[] = [...Array<null>(lead).fill(null), ...Array.from({ length: total }, (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`)];
  while (cells.length % 7) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
}

export function Calendar({ value, onChange }: { value: Span; onChange: (v: Span) => void }) {
  const w = useWords();
  const today = indiaDay();
  const [month, setMonth] = useState(today.slice(0, 7));
  return (
    <Card>
      <T bold center accessibilityLiveRegion="polite">{w.month(month)}</T>
      <View accessibilityRole="grid">
        <View style={{ flexDirection: "row" }}>{w.weekdays.map((d) => <View key={d} style={{ flex: 1, alignItems: "center" }}><T size="small" soft maxFontSizeMultiplier={1.1} numberOfLines={1}>{d}</T></View>)}</View>
        {weeks(month).map((week, i) => (
          <View key={i} style={{ flexDirection: "row" }}>{week.map((d, n) => {
            if (!d) return <View key={n} style={{ flex: 1 }} />;
            const on = !!value && d >= value.start && d <= value.end;
            return (
              <Pressable key={d} accessibilityRole="button" accessibilityLabel={w.day(d)} accessibilityState={{ selected: on }} aria-pressed={on} onPress={() => onChange(pick(value, d))}
                style={{ flex: 1, minHeight: 46, alignItems: "center", justifyContent: "center", backgroundColor: on ? color.brand : undefined, borderWidth: d === today ? 1 : 0, borderColor: color.soft, borderRadius: 6 }}>
                <T bold={on} tint={on ? color.onBrand : undefined} maxFontSizeMultiplier={1.3}>{String(Number(d.slice(8)))}</T>
              </Pressable>
            );
          })}</View>
        ))}
      </View>
      <Row style={{ flexWrap: "nowrap", marginTop: space.s }}><Button icon="chevron-left" label={w.t("earlier")} onPress={() => setMonth(moveMonth(month, -1))} style={{ flex: 1 }} /><Button label={w.t("later")} onPress={() => setMonth(moveMonth(month, 1))} style={{ flex: 1 }} /></Row>
    </Card>
  );
}
