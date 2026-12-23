import { Tabs } from "expo-router";
import { useSafeAreaInsets } from "react-native-safe-area-context";
import { color } from "@/core/theme";
import { Icon, T, type IconName } from "@/core/ui";
import { useWords } from "@/core/words";
import { useMe } from "@/features/session/session";

function icon(name: IconName) {
  return function TabIcon({ color: c }: { color: unknown }) {
    return <Icon name={name} tint={String(c)} />;
  };
}

// Hindi letters are taller than English ones, so the name gets its own line height
function Label({ color: c, children }: { color: unknown; children: string }) {
  return <T size="small" bold tint={String(c)} maxFontSizeMultiplier={1.2} numberOfLines={1}>{children}</T>;
}

export default function TabsLayout() {
  const { t } = useWords();
  const me = useMe();
  const { bottom } = useSafeAreaInsets();
  return (
    <Tabs screenOptions={{ headerShown: false, tabBarActiveTintColor: color.brand, tabBarInactiveTintColor: color.soft, tabBarLabel: Label, tabBarStyle: { height: 66 + bottom, paddingTop: 4, backgroundColor: color.surface, borderTopColor: color.line } }}>
      <Tabs.Screen name="index" options={{ title: t("tab_home"), tabBarIcon: icon("home") }} />
      <Tabs.Screen name="days" options={{ title: t("tab_days"), tabBarIcon: icon("calendar") }} />
      <Tabs.Screen name="team" options={{ title: t("tab_team"), tabBarIcon: icon("users"), href: me.permissions.includes("attendance.view") ? "/team" : null }} />
      <Tabs.Screen name="more" options={{ title: t("tab_more"), tabBarIcon: icon("menu"), tabBarBadge: me.unread ? me.unread : undefined, tabBarBadgeStyle: { backgroundColor: color.waitFill, color: color.ink } }} />
    </Tabs>
  );
}
