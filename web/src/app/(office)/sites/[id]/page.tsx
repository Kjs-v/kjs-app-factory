import type { Metadata } from "next";
import { SiteEditor } from "@/features/sites/editor";

export const metadata: Metadata = { title: "Site" };
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <SiteEditor id={id === "new" ? null : id} />;
}
