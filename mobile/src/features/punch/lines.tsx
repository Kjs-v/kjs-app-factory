import { View } from "react-native";
import type { Punch } from "@api";
import { color, space } from "@/core/theme";
import { Row, Status, T } from "@/core/ui";
import { useWords } from "@/core/words";

const HIDE = new Set(["offline"]);
export function PunchLines({ punches }: { punches: Punch[] }) {
  const w = useWords();
  return punches.map((p, i) => (
    <View key={p.id} style={{ gap: space.xs, paddingTop: i ? space.m : 0, borderTopWidth: i ? 1 : 0, borderColor: color.line }}>
      <Row style={{ justifyContent: "space-between" }}><T bold size="large">{w.t(p.kind === "in" ? "punch_in" : "punch_out")} {w.time(p.at)}</T>{p.state !== "ok" && <Status value={p.state} />}</Row>
      {p.flags.filter((f) => p.state !== "ok" || !HIDE.has(f)).map((f) => <T key={f} soft>{w.flag(f)}</T>)}
      {p.entered_by && <T soft>{w.t("by_person", { name: p.entered_by, reason: p.reason ?? "" })}</T>}
      {p.note && <T soft>{w.t("decision_note", { note: p.note })}</T>}
    </View>
  ));
}
