import type { Me, Tokens } from "@api";
import { ApiError, call, setTokens } from "@/core/api";
import { store } from "@/core/store";

/** Uses the code. It works only once, so after that a lost answer to /me is not a failed sign-in:
 *  the person is signed in, and only the profile has to be asked for again. */
export async function enter(body: object): Promise<{ me: Me | null; problem: unknown }> {
  await setTokens(await call<Tokens>("POST", "/auth/verify", body));
  try {
    await store.set("me", null); // on a shared phone this is still the person before
    const me = await call<Me>("GET", "/me");
    await store.set("me", JSON.stringify(me));
    return { me, problem: null };
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) throw e;
    return { me: null, problem: e };
  }
}
