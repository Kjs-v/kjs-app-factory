import { QueryClient, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Page } from "@api";
import { ApiError, call } from "./api";

export const client = new QueryClient({
  defaultOptions: { queries: { staleTime: 15_000, networkMode: "always", retry: (n, e) => n < 1 && e instanceof ApiError && e.status >= 500 }, mutations: { networkMode: "always" } },
});
export const useGet = <T>(path: string | null, every?: number) => useQuery<T>({ queryKey: [path], queryFn: () => call<T>("GET", path!), enabled: path !== null, refetchInterval: every });
export function useList<T>(path: string) {
  const q = useInfiniteQuery({
    queryKey: ["list", path], initialPageParam: "", getNextPageParam: (p: Page<T>) => p.next_cursor ?? undefined,
    queryFn: ({ pageParam }) => call<Page<T>>("GET", pageParam ? `${path}${path.includes("?") ? "&" : "?"}cursor=${encodeURIComponent(pageParam)}` : path),
  });
  return { ...q, data: q.data?.pages.flatMap((p) => p.items) };
}
/** A change. Afterwards everything on the screen is read again. */
export function useSend<I = void>(run: (i: I) => Promise<unknown>, done?: () => void) {
  const c = useQueryClient();
  return useMutation<unknown, unknown, I>({ mutationFn: run, onSuccess: async () => { await c.invalidateQueries(); done?.(); } });
}
