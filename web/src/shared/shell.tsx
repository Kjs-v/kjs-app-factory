"use client";
import clsx from "clsx";
import { Building2, CalendarClock, ClipboardCheck, FileSpreadsheet, Lock, LogOut, Menu, Palmtree, ScanSearch, ScrollText, Settings, ShieldCheck, Sun, Users } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import type { Summary } from "@api";
import { useGet, useMe } from "./api";
import { Button, Load } from "./ui";

// New module: add a line here with its permission.
const NAV = [
  { href: "/", text: "Today", icon: Sun, need: ["attendance.view"] },
  { href: "/approvals", text: "Approvals", icon: ClipboardCheck, need: ["punches.review", "corrections.decide", "faces.review", "leave.decide", "leave.approve_hr"] },
  { href: "/employees", text: "Employees", icon: Users, need: ["employees.view"] },
  { href: "/leave", text: "Leave", icon: Palmtree, need: ["leave.decide", "leave.approve_hr", "leave.manage"] },
  { href: "/sites", text: "Sites", icon: Building2, need: ["sites.manage"] },
  { href: "/shifts", text: "Shifts and holidays", icon: CalendarClock, need: ["shifts.manage"] },
  { href: "/reports", text: "Reports", icon: FileSpreadsheet, need: ["reports.run"] },
  { href: "/months", text: "Month lock", icon: Lock, need: ["months.lock"] },
  { href: "/roles", text: "Roles", icon: ShieldCheck, need: ["roles.manage"] },
  { href: "/settings", text: "Settings", icon: Settings, need: ["settings.manage"] },
  { href: "/hints", text: "Look closer", icon: ScanSearch, need: ["audit.view"] },
  { href: "/audit", text: "Audit log", icon: ScrollText, need: ["audit.view"] },
];

export function Shell({ children }: { children: ReactNode }) {
  const me = useMe();
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const can = (need: string[]) => need.some((n) => me.data?.permissions.includes(n));
  const summary = useGet<Summary>(can(["attendance.view"]) ? "/attendance/summary" : null, { refresh: 60_000 });
  const waiting = summary.data ? summary.data.waiting_punches + summary.data.waiting_corrections + summary.data.waiting_faces + summary.data.waiting_leave : 0;
  const items = NAV.filter((n) => can(n.need));
  const here = [...NAV].sort((a, b) => b.href.length - a.href.length).find((n) => (n.href === "/" ? path === "/" : path.startsWith(n.href)));
  const allowed = !here || can(here.need);

  async function out() {
    await fetch("/api/session", { method: "DELETE" }).catch(() => null);
    window.location.assign("/login");
  }
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[15rem_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-20 focus:m-2 focus:rounded-lg focus:bg-surface focus:p-3">Skip to content</a>
      <aside className="flex flex-col border-line bg-surface max-lg:border-b lg:sticky lg:top-0 lg:h-dvh lg:border-r">
        <div className="flex items-center justify-between px-5 py-3 lg:py-5">
          <span className="font-semibold tracking-tight">{me.data?.company_name ?? "KJS People"}</span>
          <button type="button" className="grid size-11 place-items-center lg:hidden" aria-expanded={open} aria-controls="nav" aria-label="Menu" onClick={() => setOpen(!open)}><Menu className="size-5" aria-hidden /></button>
        </div>
        <nav id="nav" className={clsx("flex flex-1 flex-col gap-0.5 overflow-y-auto px-3 pb-3 lg:flex", !open && "max-lg:hidden")}>
          {items.map((n) => (
            <Link key={n.href} href={n.href} onClick={() => setOpen(false)} aria-current={here?.href === n.href ? "page" : undefined}
              className={clsx("flex min-h-11 items-center gap-3 rounded-lg px-3", here?.href === n.href ? "bg-brand-tint font-medium text-brand-deep" : "text-soft hover:bg-ground hover:text-ink")}>
              <n.icon className="size-4.5" aria-hidden />{n.text}
              {n.href === "/approvals" && waiting > 0 && <span className="ml-auto rounded-md bg-wait-fill px-1.5 text-sm font-semibold text-ink tabular-nums">{waiting}<span className="sr-only"> waiting</span></span>}
            </Link>
          ))}
          <div className="mt-auto border-t border-line pt-3">
            <p className="px-3 text-sm text-soft">{me.data ? `${me.data.name}, ${me.data.employee_code}` : ""}</p>
            <button type="button" onClick={out} className="flex min-h-11 w-full items-center gap-3 rounded-lg px-3 text-soft hover:bg-ground hover:text-ink"><LogOut className="size-4.5" aria-hidden />Sign out</button>
          </div>
        </nav>
      </aside>
      <main id="main" className="mx-auto w-full max-w-6xl min-w-0 px-4 py-6 sm:px-8 sm:py-8">
        <Load q={me}>{() => items.length === 0
          ? <div className="flex max-w-md flex-col items-start gap-3"><h1 className="text-2xl font-semibold">This website is for HR and supervisors</h1><p className="text-soft">Your own attendance is in the phone app. If you should have access here, ask an admin to give you a role.</p><Button onClick={out}>Sign out</Button></div>
          : allowed ? children : <p className="text-soft">You don&apos;t have permission for this page.</p>}</Load>
      </main>
    </div>
  );
}
