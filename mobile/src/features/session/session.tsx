import { randomUUID } from "expo-crypto";
import * as Device from "expo-device";
import Constants from "expo-constants";
import { addNetworkStateListener } from "expo-network";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { AppState, Platform } from "react-native";
import type { Me } from "@api";
import { call, isOffline, loadTokens, onSignedOut, setTokens, signedInAs } from "@/core/api";
import { confirm } from "@/core/clock";
import { client } from "@/core/query";
import { store } from "@/core/store";
import { LanguageContext, isLanguage, type Language } from "@/core/words";
import { flush, onQueueChange, tidy, waitingCount } from "@/features/punch/queue";
import { enter } from "./enter";

type State = { step: "loading" | "out" | "in"; me: Me | null; offline: boolean; waiting: number; problem: unknown };
type Session = State & { signIn: (id: string, code: string) => Promise<void>; signOut: () => Promise<void>; refresh: () => Promise<void>; send: () => Promise<void> };
const Context = createContext<Session | null>(null);
/** Stays the same on this phone until the app is removed, whoever signs in. */
async function installId(): Promise<string> {
  const old = await store.get("install");
  if (old) return old;
  const id = randomUUID();
  await store.set("install", id);
  return id;
}

export function useSession(): Session {
  const v = useContext(Context);
  if (!v) throw new Error("outside the session");
  return v;
}
/** Only on screens behind the sign-in. */
export function useMe(): Me {
  const { me } = useSession();
  if (!me) throw new Error("not signed in");
  return me;
}
export const version = Constants.expoConfig?.version ?? "0.0.0";

export function SessionProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<State>({ step: "loading", me: null, offline: false, waiting: 0, problem: null });
  const [lang, setLangState] = useState<Language>("en");
  const who = useRef<string | null>(null);

  const refresh = useCallback(async () => {
    const session = signedInAs();
    try {
      const me = await call<Me>("GET", "/me");
      if (signedInAs() !== session) return; // a late answer for the person before
      who.current = me.id;
      await store.set("me", JSON.stringify(me));
      await confirm(me.server_time);
      if (signedInAs() !== session) return;
      setState((s) => ({ ...s, step: "in", me, offline: false, problem: null }));
    } catch (e) {
      if (signedInAs() !== session) return;
      // The last known profile is enough to punch without network
      setState((s) => (isOffline(e) ? { ...s, offline: true, problem: s.me ? null : e } : { ...s, problem: s.me ? null : e }));
    }
  }, []);
  const send = useCallback(async () => {
    const id = who.current;
    if (!id) return;
    const done = await flush(id);
    if (done.size) await client.invalidateQueries();
  }, []);

  useEffect(() => {
    onSignedOut(() => {
      who.current = null;
      client.clear();
      setState((s) => ({ ...s, step: "out", me: null, problem: null }));
    });
    void (async () => {
      try {
        const saved = await store.get("language");
        if (isLanguage(saved)) setLangState(saved);
        if (!(await loadTokens())) return setState((s) => ({ ...s, step: "out" }));
        const last = await store.get("me");
        if (last) {
          const me = JSON.parse(last) as Me;
          who.current = me.id;
          setState((s) => ({ ...s, step: "in", me }));
        }
        await refresh();
        await send();
        await tidy();
      } catch (e) {
        setState((s) => ({ ...s, problem: e }));
      }
    })();
  }, [refresh, send]);

  useEffect(() => {
    const count = () => { if (who.current) void waitingCount(who.current).then((n) => setState((s) => ({ ...s, waiting: n })), () => {}); };
    count();
    const stopQueue = onQueueChange(count);
    let wasActive = AppState.currentState === "active";
    const app = AppState.addEventListener("change", (a) => {
      if (a === "active" && !wasActive && who.current) void refresh().then(send);
      wasActive = a === "active";
    });
    const net = addNetworkStateListener((n) => {
      // A short random wait, so a whole site doesn't call the server at the same second
      if (n.isConnected && who.current) setTimeout(() => void send(), Math.random() * 4000);
    });
    return () => { stopQueue(); app.remove(); net.remove(); };
  }, [refresh, send, state.me?.id]);

  // While something waits, try again every minute or so
  useEffect(() => {
    if (!state.waiting) return;
    const timer = setInterval(() => void send(), 60_000 + Math.random() * 15_000);
    return () => clearInterval(timer);
  }, [state.waiting, send]);

  const value = useMemo<Session>(() => ({
    ...state, refresh, send,
    signIn: async (employee_code, code) => {
      const device = { platform: Platform.OS === "ios" ? "ios" : "android", model: `${Device.manufacturer ?? ""} ${Device.modelName ?? ""}`.trim().slice(0, 80), app_version: version, install_id: await installId() };
      const { me, problem } = await enter({ employee_code, code, device });
      client.clear();
      // Signed in, but without a profile yet: the start screen offers "Try again", which asks only for that
      if (!me) return setState((s) => ({ ...s, step: "loading", me: null, problem }));
      who.current = me.id;
      setState((s) => ({ ...s, step: "in", me, offline: false, problem: null }));
      void send();
    },
    signOut: async () => {
      await call("POST", "/auth/logout", undefined, 5).catch(() => {});
      who.current = null;
      await setTokens(null);
      await store.set("me", null);
      client.clear();
      setState((s) => ({ ...s, step: "out", me: null, waiting: 0, problem: null }));
    },
  }), [state, refresh, send]);
  const words = useMemo(() => ({ lang, setLang: (l: Language) => { setLangState(l); void store.set("language", l); } }), [lang]);
  return <LanguageContext.Provider value={words}><Context.Provider value={value}>{children}</Context.Provider></LanguageContext.Provider>;
}
