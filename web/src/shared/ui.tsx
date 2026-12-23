"use client";
import clsx from "clsx";
import { LoaderCircle, X } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useId, useRef, type ComponentProps, type ReactNode } from "react";
import type { ApiError } from "./api";
import { STATUS, type Tone } from "./words";

const LOOK = {
  main: "bg-brand text-white hover:bg-brand-deep",
  plain: "border border-line bg-surface hover:border-soft",
  danger: "border border-stop/40 bg-surface text-stop hover:bg-stop-tint",
  quiet: "text-brand hover:bg-brand-tint",
};
type Look = keyof typeof LOOK;
const button = (look: Look, small?: boolean) =>
  clsx("inline-flex items-center justify-center gap-2 rounded-lg font-medium whitespace-nowrap transition-colors disabled:cursor-not-allowed disabled:opacity-55",
    small ? "min-h-9 px-3 text-sm" : "min-h-11 px-4", LOOK[look]);

export function Button({ look = "plain", small, busy, children, ...p }: ComponentProps<"button"> & { look?: Look; small?: boolean; busy?: boolean }) {
  return (
    <button type="button" {...p} disabled={p.disabled || busy} aria-busy={busy} className={clsx(button(look, small), p.className)}>
      {busy && <LoaderCircle className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}
export const LinkButton = ({ look = "plain", small, ...p }: ComponentProps<typeof Link> & { look?: Look; small?: boolean }) => <Link {...p} className={button(look, small)} />;

export function Head({ title, children, note }: { title: string; note?: ReactNode; children?: ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-balance">{title}</h1>
        {note && <p className="mt-1 max-w-2xl text-soft">{note}</p>}
      </div>
      <div className="flex flex-wrap gap-2">{children}</div>
    </header>
  );
}
export const Panel = ({ className, ...p }: ComponentProps<"section">) => <section {...p} className={clsx("rounded-xl border border-line bg-surface", className)} />;

const TONES: Record<Tone, string> = {
  in: "bg-in-tint text-in", wait: "bg-wait-tint text-wait", stop: "bg-stop-tint text-stop", calm: "bg-calm-tint text-calm", plain: "bg-ground text-soft",
};
export const Tag = ({ tone = "plain", children }: { tone?: Tone; children: ReactNode }) => (
  <span className={clsx("inline-block rounded-md px-2 py-0.5 text-sm font-medium whitespace-nowrap", TONES[tone])}>{children}</span>
);
export function Status({ value }: { value: string }) {
  const [text, tone] = STATUS[value] ?? [value, "plain" as const];
  return <Tag tone={tone}>{text}</Tag>;
}

export const Problem = ({ error }: { error: ApiError | null | undefined }) =>
  error ? <p role="alert" className="rounded-lg bg-stop-tint px-4 py-3 text-stop">{error.message}</p> : null;

/** Loading, error and empty in one place, so no screen is ever stuck or blank. */
export function Load<T>({ q, empty, children }: { q: { data?: T; error: ApiError | null; refetch: () => unknown }; empty?: ReactNode; children: (data: T) => ReactNode }) {
  if (q.data === undefined && q.error)
    return (
      <div className="flex flex-col items-start gap-3 p-5">
        <Problem error={q.error} />
        <Button small onClick={() => q.refetch()}>Try again</Button>
      </div>
    );
  if (q.data === undefined) return <p className="flex items-center gap-2 p-5 text-soft" role="status"><LoaderCircle className="size-4 animate-spin" aria-hidden />Loading</p>;
  if (empty && Array.isArray(q.data) && q.data.length === 0) return <div className="p-6 text-soft">{empty}</div>;
  return <>{children(q.data)}</>;
}

export function Field({ label, help, children }: { label: string; help?: string; children: (id: string) => ReactNode }) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="font-medium">{label}</label>
      {children(id)}
      {help && <p className="text-sm text-soft">{help}</p>}
    </div>
  );
}
const box = "min-h-11 w-full rounded-lg border border-line bg-surface px-3 disabled:bg-ground";
export const Input = ({ label, help, ...p }: ComponentProps<"input"> & { label: string; help?: string }) => <Field label={label} help={help}>{(id) => <input id={id} {...p} className={box} />}</Field>;
export const Select = ({ label, help, ...p }: ComponentProps<"select"> & { label: string; help?: string }) => <Field label={label} help={help}>{(id) => <select id={id} {...p} className={box} />}</Field>;
export const Area = ({ label, help, ...p }: ComponentProps<"textarea"> & { label: string; help?: string }) => <Field label={label} help={help}>{(id) => <textarea id={id} rows={3} {...p} className={clsx(box, "py-2")} />}</Field>;
export const Check = ({ label, ...p }: ComponentProps<"input"> & { label: ReactNode }) => (
  <label className="flex min-h-11 items-center gap-3"><input type="checkbox" {...p} className="size-5 accent-brand" /><span>{label}</span></label>
);

export function Dialog({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  useEffect(() => {
    const d = ref.current;
    if (d && !d.open) d.showModal();
  }, []);
  return (
    <dialog ref={ref} onClose={onClose} aria-labelledby={id} className="m-auto w-[min(34rem,calc(100vw-2rem))] rounded-xl bg-surface p-0 text-ink">
      <div className="flex items-center justify-between border-b border-line px-5 py-3">
        <h2 id={id} className="text-lg font-semibold">{title}</h2>
        <button type="button" aria-label="Close" onClick={() => ref.current?.close()} className="grid size-11 place-items-center rounded-lg hover:bg-ground"><X className="size-5" aria-hidden /></button>
      </div>
      <div className="flex flex-col gap-4 p-5">{children}</div>
    </dialog>
  );
}

export function Table({ heads, children }: { heads: string[]; children: ReactNode }) {
  return (
    <div className="relative overflow-x-auto">
      <table className="w-full text-left">
        <thead><tr className="border-b border-line">{heads.map((h) => <th key={h} scope="col" className="px-4 py-3 text-sm font-medium whitespace-nowrap text-soft">{h}</th>)}</tr></thead>
        <tbody className="[&_td]:px-4 [&_td]:py-3 [&_tr]:border-b [&_tr]:border-line [&_tr:last-child]:border-0">{children}</tbody>
      </table>
    </div>
  );
}
export const More = ({ q }: { q: { hasNextPage: boolean; isFetchingNextPage: boolean; fetchNextPage: () => unknown } }) =>
  q.hasNextPage ? <div className="border-t border-line p-3 text-center"><Button small busy={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>Show more</Button></div> : null;

/** Filters live in the address, so a view can be shared and Back works. */
export function useParam(name: string, fallback = ""): [string, (v: string) => void] {
  const params = useSearchParams();
  const router = useRouter();
  const path = usePathname();
  return [params.get(name) ?? fallback, (v) => {
    const next = new URLSearchParams(window.location.search);
    if (v && v !== fallback) next.set(name, v);
    else next.delete(name);
    router.replace(next.size ? `${path}?${next}` : path, { scroll: false });
  }];
}
