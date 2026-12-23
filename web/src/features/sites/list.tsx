"use client";
import Link from "next/link";
import type { Site } from "@api";
import { useGet } from "@/shared/api";
import { Head, LinkButton, Load, Panel, Table, Tag } from "@/shared/ui";

export const FACE: Record<string, string> = { off: "No selfie", photo: "Selfie, not matched", review: "Matched, checked by a person if different", block: "Must match" };

export function Sites() {
  const q = useGet<Site[]>("/sites");
  return (
    <>
      <Head title="Sites" note="People can punch only inside the circle you set here."><LinkButton href="/sites/new" look="main">Add a site</LinkButton></Head>
      <Panel>
        <Load q={q} empty="No sites yet. Add the first one, then add employees to it.">{(sites) => (
          <Table heads={["Site", "Circle", "Outside the circle", "Selfie", "People", ""]}>
            {sites.map((s) => (
              <tr key={s.id}>
                <td><Link href={`/sites/${s.id}`} className="font-medium hover:underline">{s.name}</Link><div className="text-sm text-soft">{s.code}{s.address && `, ${s.address}`}</div></td>
                <td>{s.radius_m} m</td><td>{s.outside_policy === "block" ? "Refused" : "Accepted, then checked"}</td><td>{FACE[s.face_policy ?? "block"]}{s.head_turn && (s.face_policy === "block" || s.face_policy === "review") && ", head turned"}</td><td>{s.people}</td>
                <td>{!s.active && <Tag>Closed</Tag>}</td>
              </tr>
            ))}
          </Table>
        )}</Load>
      </Panel>
    </>
  );
}
