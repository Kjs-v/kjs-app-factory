import type { Metadata } from "next";
import type { ReactNode } from "react";
import { Providers } from "@/shared/providers";
import "./globals.css";

export const metadata: Metadata = { title: { default: "KJS People", template: "%s · KJS People" }, robots: { index: false } };

export default function Root({ children }: { children: ReactNode }) {
  return <html lang="en"><body><Providers>{children}</Providers></body></html>;
}
