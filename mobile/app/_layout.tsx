import { QueryClientProvider } from "@tanstack/react-query";
import { Stack } from "expo-router";
import * as SplashScreen from "expo-splash-screen";
import { StatusBar } from "expo-status-bar";
import { useEffect } from "react";
import { SafeAreaProvider } from "react-native-safe-area-context";
import { client } from "@/core/query";
import { color } from "@/core/theme";
import { Button, Problem, Screen } from "@/core/ui";
import { useWords } from "@/core/words";
import { SessionProvider, useSession } from "@/features/session/session";

void SplashScreen.preventAutoHideAsync().catch(() => {});

function Routes() {
  const { step, me, problem, refresh, send } = useSession();
  const { t } = useWords();
  const waiting = step === "loading" && !problem;
  useEffect(() => { if (!waiting) void SplashScreen.hideAsync().catch(() => {}); }, [waiting]);
  if (waiting) return null;
  if (step === "loading") return <Screen><Problem error={problem} /><Button label={t("retry")} onPress={() => void refresh().then(send)} /></Screen>;
  const inside = step === "in" && me !== null;
  const ready = inside && me.notice_accepted;
  return (
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: color.ground } }}>
      <Stack.Protected guard={ready}>
        <Stack.Screen name="(tabs)" />
        <Stack.Screen name="punch" options={{ gestureEnabled: false }} />
        <Stack.Screen name="face" /><Stack.Screen name="day/[date]" /><Stack.Screen name="approvals" /><Stack.Screen name="leave" /><Stack.Screen name="leave-ask" /><Stack.Screen name="messages" /><Stack.Screen name="assist" />
      </Stack.Protected>
      <Stack.Protected guard={inside && !ready}><Stack.Screen name="notice" /></Stack.Protected>
      <Stack.Protected guard={!inside}><Stack.Screen name="login" /></Stack.Protected>
    </Stack>
  );
}
export default function Root() {
  return <SafeAreaProvider><QueryClientProvider client={client}><SessionProvider><StatusBar style="dark" /><Routes /></SessionProvider></QueryClientProvider></SafeAreaProvider>;
}
