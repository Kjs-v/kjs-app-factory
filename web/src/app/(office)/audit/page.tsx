import type { Metadata } from "next";
import { Audit } from "@/features/access/audit";

export const metadata: Metadata = { title: "Audit log" };
export default Audit;
