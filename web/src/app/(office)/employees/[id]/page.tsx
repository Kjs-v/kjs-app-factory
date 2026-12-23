import type { Metadata } from "next";
import { Person } from "@/features/employees/person";

export const metadata: Metadata = { title: "Employee" };
export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  return <Person id={(await params).id} />;
}
