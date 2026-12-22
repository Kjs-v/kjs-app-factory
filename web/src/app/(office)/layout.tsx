import { Suspense, type ReactNode } from "react";
import { Shell } from "@/shared/shell";

export default function Office({ children }: { children: ReactNode }) {
  return <Shell><Suspense>{children}</Suspense></Shell>;
}
