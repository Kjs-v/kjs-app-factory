"use client";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { Me, Page } from "@api";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

export async function call<T = void>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData;
  let r: Response;
  try {
    r = await fetch(`/api/v1${path}`, {
      method, body: form ? body : body === undefined ? undefined : JSON.stringify(body),
      headers: body !== undefined && !form ? { "Content-Type": "application/json" } : undefined,
    });
  } catch {
    throw new ApiError(0, "offline", "No connection. Check the internet and try again.");
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (r.ok) return data as T;
  if (r.status === 401) window.location.assign("/login");
  const field = Array.isArray(data?.details) ? data.details[0] : null;
  const extra = field?.field ? ` ${String(field.field).replaceAll("_", " ")}: ${field.problem}` : "";
  throw new ApiError(r.status, data?.code ?? "error", (data?.message ?? "Something went wrong.") + extra, data?.details);
}

export function query(params: Record<string, string | number | null | undefined>): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v !== "" && v !== null && v !== undefined) q.set(k, String(v));
  return q.size ? `?${q}` : "";
}

export function useGet<T>(path: string | null, options: { refresh?: number } = {}) {
  return useQuery<T, ApiError>({
    queryKey: [path], queryFn: () => call<T>("GET", path!), enabled: path !== null, refetchInterval: options.refresh,
  });
}

/** A long list, one page at a time. */
export function useList<T>(path: string, params: Record<string, string | number | null | undefined> = {}, refresh?: number) {
  const q = useInfiniteQuery<Page<T>, ApiError, { pages: Page<T>[] }, unknown[], string | null>({
    queryKey: [path, params], initialPageParam: null, refetchInterval: refresh,
    queryFn: ({ pageParam }) => call<Page<T>>("GET", path + query({ ...params, cursor: pageParam })),
    getNextPageParam: (last) => last.next_cursor ?? undefined,
  });
  return { ...q, items: q.data?.pages.flatMap((p) => p.items) };
}

/** A change. Afterwards everything on the screen is read again, so no page shows old numbers. */
export function useSend<I = void, O = void>(run: (input: I) => Promise<O>, done?: (out: O) => void) {
  const client = useQueryClient();
  return useMutation<O, ApiError, I>({
    mutationFn: run,
    onSuccess: async (out) => {
      await client.invalidateQueries();
      done?.(out);
    },
  });
}

export const useMe = () => useGet<Me>("/me");
