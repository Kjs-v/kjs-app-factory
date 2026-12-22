import { router, type Href } from "expo-router";
import { useEffect } from "react";
import { Pressable } from "react-native";
import type { Notice } from "@api";
import { call } from "@/core/api";
import { useList } from "@/core/query";
import { color, space } from "@/core/theme";
import { Button, Card, Load, Screen, T } from "@/core/ui";
import { indiaDay, useWords } from "@/core/words";
import { sentence } from "@/features/session/message";
import { useSession } from "@/features/session/session";

// Links the app knows. Others belong to the website
const known = (l: string): Href | null => (/^\/day\/\d{4}-\d\d-\d\d$/.test(l) || l === "/face" || l === "/approvals" || l === "/leave" ? (l as Href) : null);

export default function Messages() {
  const w = useWords();
  const { refresh } = useSession();
  const q = useList<Notice>("/notifications");
  const loaded = q.data !== undefined;
  useEffect(() => { if (loaded) void call("POST", "/notifications/read").then(refresh, () => {}); }, [loaded, refresh]);
  return (
    <Screen edges={["top", "bottom"]} footer={<Button label={w.t("close")} onPress={() => router.back()} />}>
      <T size="title" bold accessibilityRole="header">{w.t("messages")}</T>
      <Load q={q} empty={w.t("no_messages")}>{(items) => <Card style={{ padding: 0, gap: 0, overflow: "hidden" }}>{items.map((n, i) => {
        const link = known(n.link);
        return <Pressable key={n.id} disabled={!link} accessibilityRole={link ? "button" : undefined} onPress={() => link && router.push(link)} style={{ padding: space.m, borderTopWidth: i ? 1 : 0, borderColor: color.line, backgroundColor: n.read_at ? undefined : color.brandTint }}><T bold={!n.read_at}>{sentence(n, w)}</T><T size="small" soft>{w.day(indiaDay(new Date(n.created_at)))}, {w.time(n.created_at)}</T></Pressable>;
      })}</Card>}</Load>
      {q.hasNextPage && <Button label={w.t("more_items")} busy={q.isFetchingNextPage} onPress={() => void q.fetchNextPage()} />}
    </Screen>
  );
}
